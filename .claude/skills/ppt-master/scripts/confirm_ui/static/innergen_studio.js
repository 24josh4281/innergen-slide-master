/* Source-backed choices and illustrative layout previews. No acquisition happens here. */
(function (global) {
    "use strict";
    function node(tag, cls, text) {
        var n = document.createElement(tag); n.className = cls || "";
        if (text != null) n.textContent = text;
        return n;
    }
    function recommended(data, state) {
        if (data.consulting_structure) {
            return data.consulting_structure.goals[effectiveGoal(state)].layouts.slice();
        }
        var a = data.recommended_by_report[state.innergen_report_type] || ["evidence", "matrix", "process"];
        var b = data.recommended_by_business[state.innergen_business_type] || ["matrix"];
        return Array.from(new Set(a.slice(0, 2).concat(b, a))).slice(0, 3);
    }
    // v24: mirrors consulting_structure.V24_BUSINESS_GOALS.
    var V24_BUSINESS_GOALS = { reduction: "decarbonization", climate_risk: "materiality_risk",
        esg_rating: "materiality_risk", climate_tech: "strategy_portfolio" };
    function effectiveGoal(state) {
        if (state.structure_goal && state.structure_goal !== "auto") return state.structure_goal;
        var mode = state.style_delivery_mode || "", report = state.innergen_report_type;
        if (mode.indexOf("education_") === 0) return "education";
        if (mode === "proposal" || report === "proposal") return "proposal";
        if (report === "interim") return "progress";
        if (state.innergen_business_type === "regulatory") return "requirements";
        if (report === "final") return "diagnosis";
        if (report === "kickoff") return "problem_solving";
        return V24_BUSINESS_GOALS[state.innergen_business_type] || "overview";
    }
    function contentMode(state) {
        var mode = state.style_delivery_mode || "";
        return mode.indexOf("education_") === 0 ? "education" :
            (["presentation", "proposal"].indexOf(mode) >= 0 ? mode : "report");
    }
    // Mode sizes plus the family's pinned roles (fixed template geometry), in px.
    function modePx(p, m, modeId) {
        var px = Object.assign({}, m.px), pinned = (p.typography_pt_overrides || {})[modeId] || {};
        Object.keys(pinned).forEach(function (role) { px[role] = pinned[role] / .75; });
        return px;
    }
    // v22: density preset (compact by default) replaces mode sizes for the family canvas.
    function densityPx(data, state, p, m) {
        var density = state.density || p.density_default || "standard";
        var preset = (data.density_presets || {})[density], canvas = state.canvas || p.canvas;
        if (density !== "standard" && preset && preset.px_by_canvas && preset.px_by_canvas[canvas]) {
            return Object.assign({}, preset.px_by_canvas[canvas]);
        }
        return modePx(p, m, state.style_delivery_mode);
    }
    function fontName(data, state, p) {
        var key = state.font_family || "family_default", fonts = data.fonts || {};
        return fonts[key] ? fonts[key].family : p.font;
    }
    function applyTypography(data, state, p, m) {
        var px = densityPx(data, state, p, m), family = fontName(data, state, p);
        var gopt = (data.feedback_options || []).filter(function (o) { return o.id === "governing_size"; })[0];
        var gscale = gopt && gopt.scale ? (gopt.scale[state.governing_size || "standard"] || 1) : 1;
        if (gscale !== 1 && px.governing) {
            var gpt = Math.min(Math.max(px.governing * 0.75 * gscale, gopt.min_pt || 0), gopt.max_pt || 999);
            px.governing = Math.round(gpt * 2) / 2 / 0.75;
        }
        state.typography = { name: "v17-" + state.style_family + "-" + (state.density || p.density_default || "standard"),
            heading: { cjk: family, latin: family }, body: { cjk: family, latin: family },
            body_size: px.body, body_size_unit: "px",
            sizes: Object.assign({}, px, { subtitle: px.governing, annotation: px.note }) };
    }
    // Governing-message mode recommended for a delivery mode (2026-12-11, governing-modes-v40 §2).
    function governingModeDefault(data, delivery) {
        var opt = (data.feedback_options || []).filter(function (o) { return o.id === "governing_mode"; })[0];
        if (!opt) return null;
        return (opt.default_by_mode || {})[delivery] || opt.default;
    }
    function apply(data, state, field, value) {
        var priorGoverning = governingModeDefault(data, state.style_delivery_mode);
        // "어떤 자료인가" (2026-12-11): one answer sets report type and delivery mode together.
        if (field === "studio_purpose") {
            var pair = String(value).split("|");
            if (pair.length !== 2 || !data.report_types[pair[0]] || !data.modes[pair[1]]) return;
            state.innergen_report_type = pair[0]; field = "style_delivery_mode"; value = pair[1];
        }
        // A structure the user clicked stays until they ask for the recommendation again.
        if (field === "layout_choice") state.studio_layout_user = true;
        state[field] = value;
        var p = data.profiles[state.style_family], m = data.modes[state.style_delivery_mode];
        if (!p || !m) return;
        state.design_standard_version = data.version;
        if (data.consulting_structure) state.structure_standard_version = data.consulting_structure.version;
        if (field === "style_family" || field === "style_delivery_mode") {
            state.canvas = p.canvas;
            state.visual_style = "custom";
            state.delivery_purpose = state.style_delivery_mode === "presentation" ? "presentation" : "text";
            state.color = { name: "v17-" + state.style_family, palette: {
                background: p.colors.background, secondary_bg: p.colors.panel,
                primary: p.colors.primary, accent: p.colors.accent,
                secondary_accent: p.colors.muted, body_text: p.colors.text
            }};
            if (!state.density) state.density = p.density_default || "compact";
            if (!state.content_detail) state.content_detail = "specific";
            if (!state.font_family) state.font_family = "family_default";
            if (!state.governing_size) state.governing_size = "standard";
            state.governing_lines = "1";
            // Follow the delivery mode's recommendation unless the user picked another mode.
            var nextGoverning = governingModeDefault(data, state.style_delivery_mode);
            if (nextGoverning && (!state.governing_mode || state.governing_mode === priorGoverning)) state.governing_mode = nextGoverning;
            applyTypography(data, state, p, m);
        }
        if (field === "density" || field === "font_family" || field === "governing_size") applyTypography(data, state, p, m);
        if (field === "media_mode") state.image_usage = data.media_modes[value].image_usage.slice();
        var layoutInputs = field === "structure_goal" || field === "innergen_report_type" ||
                field === "innergen_business_type" || field === "style_delivery_mode";
        if (!state.layout_choice || !data.layouts[state.layout_choice] || (layoutInputs && !state.studio_layout_user) ||
                (field === "studio_layout_user" && !value)) {
            state.layout_choice = recommended(data, state)[0];
        }
    }
    // One answer for "what kind of deck": report type | delivery mode (2026-12-11).
    var PURPOSES = [
        ["proposal|proposal", "제안서"],
        ["kickoff|report_reading", "착수보고 · 읽는 자료"],
        ["interim|report_reading", "중간보고 · 읽는 자료"],
        ["final|report_reading", "최종보고 · 읽는 자료"],
        ["final|presentation", "최종보고 · 발표"],
        ["briefing|presentation", "경영진 브리핑 · 발표"],
        ["education|education_lecture", "교육 · 강의(화면에 띄움)"],
        ["education|education_handout", "교육 · 배포(읽는 자료)"]
    ];
    var HINTS = {
        business: "사업별로 빠뜨리면 안 되는 항목과 추천 구조가 바뀝니다.",
        purpose: "보고 성격과 사용 방식을 한 번에 정합니다. 글자 크기 기준, 추천 구조, 거버닝 추천값이 따라 바뀝니다.",
        governing_mode: "덱 전체의 거버닝 문장 수입니다. 점검(G12)이 이 방식대로 썼는지 확인합니다.",
        density: "본문과 거버닝 글자 크기가 함께 바뀝니다.",
        content_detail: "구체형은 수치 없는 거버닝이 많으면 점검에서 경고합니다(G07).",
        font_family: "설치된 글꼴만 고를 수 있습니다.",
        media_mode: "도식·사진·아이콘을 어디까지 쓸지 정합니다. 이미지 사용 세부값은 여기에 맞춰집니다."
    };
    function select(root, label, entries, value, change, disabled, hint) {
        var wrap = node("label", "ig-field"), input = node("select");
        wrap.appendChild(node("span", "", label)); input.setAttribute("aria-label", label);
        Object.keys(entries).forEach(function (id) {
            var item = entries[id], opt = node("option", "", item.label || item.label_ko || id);
            opt.value = id; input.appendChild(opt);
        });
        input.value = value; input.disabled = !!disabled;
        input.addEventListener("change", function () { change(input.value); });
        wrap.appendChild(input);
        if (hint) wrap.appendChild(node("small", "ig-hint", hint));
        root.appendChild(wrap);
    }
    function table(headers, rows) {
        var wrap = node("div", "ig-table-wrap"), t = node("table", "ig-rich-table");
        var head = node("thead"), tr = node("tr");
        headers.forEach(function (label) { var th = node("th", "", label); th.scope = "col"; tr.appendChild(th); });
        head.appendChild(tr); t.appendChild(head);
        var body = node("tbody");
        rows.forEach(function (row) {
            var line = node("tr");
            headers.forEach(function (_, index) { line.appendChild(node("td", "", row[index] == null ? "확인 필요" : row[index])); });
            body.appendChild(line);
        });
        t.appendChild(body); wrap.appendChild(t); return wrap;
    }
    function panel(title, text, cls) {
        var p = node("div", "ig-rich-panel " + (cls || ""));
        p.appendChild(node("strong", "", title));
        if (text) p.appendChild(node("p", "", text));
        return p;
    }
    function branches(example, outputs) {
        var tree = node("div", "ig-tree"), row = node("div", "ig-tree-children");
        tree.appendChild(node("div", "ig-tree-parent", example.parent));
        example.children.forEach(function (label, i) {
            row.appendChild(panel(label, outputs ? outputs[i] : "", "ig-tree-child"));
        });
        tree.appendChild(row); return tree;
    }
    function cards(rows, cls) {
        var group = node("div", "ig-example-cards " + (cls || ""));
        rows.forEach(function (row) { group.appendChild(panel(row[0], row[1])); });
        return group;
    }
    function navigation(ex) {
        var list = node("ol", "ig-example-nav");
        ex.items.forEach(function (label, i) {
            var item = node("li", i === ex.active ? "ig-active-item" : "", label);
            if (i === ex.active) item.setAttribute("aria-current", "step");
            list.appendChild(item);
        });
        return list;
    }
    function richBody(body, layout, education) {
        var ex = layout.preview, kind = layout.pattern;
        body.className = "ig-rich-body ig-rich-" + kind;
        if (["cards", "evidence_pair", "keyword", "divider", "flow_steps", "vertical_steps", "milestones"].indexOf(kind) >= 0) {
            body.appendChild(cards(ex.cards, "ig-cards-" + kind));
        } else if (kind === "zoom" || kind === "focus") {
            var focus = node("div", "ig-focus-columns");
            focus.appendChild(navigation(ex)); focus.appendChild(panel(ex.detail_title, ex.detail));
            if (kind === "focus") focus.appendChild(cards(ex.cards, "ig-focus-notes"));
            body.appendChild(focus);
        } else if (kind === "capture") {
            var capture = node("div", "ig-capture-columns"), specimen = node("div", "ig-document-specimen");
            specimen.appendChild(node("p", "ig-specimen-label", ex.document_title));
            specimen.appendChild(table(["항목", "가상 기록"], ex.document_rows));
            specimen.appendChild(node("p", "ig-relation-note", "① 상태 · ② 출처 연결"));
            capture.appendChild(specimen); capture.appendChild(cards(ex.annotations, "ig-capture-notes"));
            body.appendChild(capture);
        } else if (kind === "heatmap") {
            var map = table(ex.headers, ex.rows);
            map.querySelectorAll("tbody tr").forEach(function (row) {
                Array.from(row.children).slice(1).forEach(function (cell) {
                    cell.className = { "확인": "ig-state-known", "부분 확인": "ig-state-partial", "미확인": "ig-state-unknown" }[cell.textContent] || "";
                });
            }); body.appendChild(map);
        } else if (kind === "concept") {
            body.appendChild(branches(ex)); body.appendChild(table(ex.headers, ex.rows));
        } else if (kind === "tree") {
            body.appendChild(branches(ex, ex.outputs));
            body.appendChild(node("p", "ig-relation-note", "선 = 과업의 포함 관계 · 업무 순서를 뜻하지 않음"));
        } else if (kind === "qa") {
            body.appendChild(panel("사례", ex.case, "ig-case"));
            body.appendChild(panel("질문", ex.question));
            var answers = node("div", "ig-answer-pair");
            answers.appendChild(panel("정답", ex.answer)); answers.appendChild(panel("이유", ex.reason)); body.appendChild(answers);
        } else if (kind === "asymmetric") {
            var cols = node("div", "ig-asymmetric-cols"), left = node("section"), right = node("section");
            left.appendChild(node("h3", "ig-band", ex.left_title));
            left.appendChild(table(["항목", "확인 내용"], ex.left_rows));
            right.appendChild(node("h3", "ig-band", ex.right_title)); right.appendChild(panel("독립 요구", ex.right_body));
            cols.appendChild(left); cols.appendChild(right); body.appendChild(cols);
            body.appendChild(node("div", "ig-integration", ex.integration));
        } else if (kind === "process_fields") {
            var steps = node("div", "ig-process-steps");
            ex.steps.forEach(function (step, i) {
                var box = node("div", "ig-process-step");
                box.appendChild(node("h3", "ig-band", String(i + 1).padStart(2, "0") + " " + step.name));
                [["입력", step.input], ["수행", step.action], ["산출", step.output]].forEach(function (row) {
                    box.appendChild(panel(row[0], row[1]));
                });
                steps.appendChild(box);
            }); body.appendChild(steps);
            body.appendChild(node("p", "ig-relation-note", "→ 앞 단계의 산출물이 다음 단계의 입력이 되는 순서 예시"));
        } else if (kind === "decision") {
            body.appendChild(node("div", "ig-decision-question", ex.question));
            var choices = node("div", "ig-decision-branches");
            [ex.yes, ex.no, ex.unknown].forEach(function (text) {
                var parts = text.split(" · "); choices.appendChild(panel(parts[0], parts.slice(1).join(" · ")));
            }); body.appendChild(choices);
        } else if (kind === "chart" || kind === "chart_table") {
            var area = node("div", "ig-chart-pair"), chart = node("div", "ig-bar-chart");
            var max = Math.max.apply(null, ex.bars.map(function (b) { return b[1]; }));
            ex.bars.forEach(function (item) {
                var row = node("div", "ig-bar-row"); row.appendChild(node("span", "", item[0]));
                var track = node("div", "ig-bar-track"), bar = node("span", "ig-bar");
                bar.style.width = item[1] / max * 100 + "%"; track.appendChild(bar); row.appendChild(track);
                row.appendChild(node("strong", "", item[1])); chart.appendChild(row);
            });
            chart.appendChild(node("p", "ig-relation-note", "0 기준 · " + ex.unit)); area.appendChild(chart);
            area.appendChild(kind === "chart_table" ? table(ex.headers, ex.rows) : panel("해석과 한계", ex.insight));
            body.appendChild(area);
        } else {
            body.appendChild(table(ex.headers, ex.rows));
        }
        if (ex.condition) body.appendChild(node("div", "ig-condition", ex.condition));
        if (education && layout.education_detail) {
            var detail = node("div", "ig-education-detail");
            layout.education_detail.forEach(function (row) { detail.appendChild(panel(row[0], row[1])); });
            body.appendChild(detail);
        }
    }
    // Plain-language use of each design family, shown on its card (2026-12-20).
    var FAMILY_USE = {
        innergen_basic: "보고서·제안서를 읽는 자료로 낼 때 (기본)",
        innergen_business: "회사·사업을 처음 소개할 때",
        innergen_final_report: "최종보고를 화면에 띄워 보고할 때",
        innergen_lecture: "교육·강의 자료를 만들 때",
        innercarry: "이너캐리 제품을 설명할 때"
    };
    // "무엇을 보여주려는가": everyday wording for structure_goal, in asking order (2026-12-20).
    var INTENTS = [
        ["auto", "추천에 맡기기", "자료 종류와 사업 성격에 맞춰 고릅니다"],
        ["procedure", "순서·절차", "무엇을 어떤 순서로, 누가 하는지"],
        ["diagnosis", "현재와 개선 비교", "지금 상태, 부족한 점, 해야 할 일"],
        ["overview", "전체 구조", "전체가 어떻게 나뉘고 연결되는지"],
        ["quantitative", "숫자·추이", "값의 차이와 변화, 그 이유"],
        ["problem_solving", "문제 쪼개기", "큰 질문을 작은 질문으로 나눠 확인"],
        ["strategy_portfolio", "대안 중 선택", "여러 안을 같은 기준으로 견줘 고르기"],
        ["materiality_risk", "위험·중요도 판단", "무엇이 더 크고 급한지"],
        ["decarbonization", "감축 수단·경로", "수단별 감축량과 비용, 목표까지의 길"],
        ["governance", "역할·체계", "누가 결정하고 누가 실행하는지"],
        ["requirements", "요건·조건 구분", "대상마다 다른 요구와 예외"],
        ["progress", "진행 현황", "한 일, 할 일, 정해야 할 것"]
    ];
    function mini(layout) {
        var kind = layout.pattern, ex = layout.preview || {}, root = node("div", "ig-mini ig-mini-" + kind);
        root.setAttribute("aria-hidden", "true");
        var labels = ex.children || ex.headers || (ex.steps && ex.steps.map(function (s) { return s.name; })) || layout.slots;
        if (kind === "qa") labels = ["사례", "질문", "정답·이유"];
        if (kind === "asymmetric") labels = ["대상 A 상세", "대상 B", "공통 통합·조건"];
        if (kind === "decision") labels = ["판단 조건", "예", "아니오", "미확인"];
        if (kind === "chart" || kind === "chart_table") labels = ["값 비교", "지표·해석", "단위·출처"];
        if (ex.cards) labels = ex.cards.map(function (row) { return row[0]; });
        if (kind === "zoom" || kind === "focus") labels = ["전체 항목", ex.detail_title, "상세·조건"];
        if (kind === "capture") labels = ["원본·화면", "설명 번호", "출처·한계"];
        labels.slice(0, 5).forEach(function (text) { root.appendChild(node("span", "", text)); });
        return root;
    }
    function preview(root, data, state, compact) {
        var profile = data.profiles[state.style_family], layout = data.layouts[state.layout_choice];
        var stage = data.report_types[state.innergen_report_type], business = data.business_types[state.innergen_business_type];
        var slide = node("div", "ig-slide ig-" + state.style_family + (compact ? " ig-compact" : ""));
        var palette = state.color && state.color.palette || {};
        slide.style.setProperty("--ig-ink", palette.body_text || profile.colors.text);
        slide.style.setProperty("--ig-primary", palette.primary || profile.colors.primary);
        slide.style.setProperty("--ig-accent", palette.accent || profile.colors.accent);
        slide.style.setProperty("--ig-panel", palette.secondary_bg || profile.colors.panel);
        slide.style.setProperty("--ig-border", profile.colors.border);
        var family = state.typography && state.typography.body && state.typography.body.cjk || profile.font;
        slide.style.fontFamily = '"' + family + '", "Malgun Gothic", sans-serif';
        var mode = data.modes[state.style_delivery_mode], ty = state.typography || {}, sizes = ty.sizes || {};
        slide.style.setProperty("--ig-ratio", profile.canvas_pt[0] + " / " + profile.canvas_pt[1]);
        slide.style.setProperty("--ig-title-size", (sizes.title == null ? mode.pt.title : Number(sizes.title) * .75) + "px");
        slide.style.setProperty("--ig-body-size", (ty.body_size == null ? mode.pt.body : Number(ty.body_size) * .75) + "px");
        slide.style.setProperty("--ig-table-size", (sizes.table == null ? mode.pt.table : Number(sizes.table) * .75) + "px");
        slide.style.setProperty("--ig-claim-size", (sizes.governing == null ? mode.pt.governing : Number(sizes.governing) * .75) + "px");
        slide.appendChild(node("div", "ig-slide-label", profile.label + " · " + mode.label + " · 구성 예시"));
        slide.appendChild(node("div", "ig-slide-title", layout.preview ? layout.preview.title : business.label_ko + " | " + layout.label));
        slide.appendChild(node("div", "ig-claim", layout.preview ? layout.preview.claim : (stage.must_have || ["핵심 판단과 근거"])[0]));
        var body = node("div", "ig-layout ig-pattern-" + layout.pattern);
        if (layout.preview) {
            slide.classList.add("ig-rich-slide");
            richBody(body, layout, contentMode(state) === "education" && !compact);
        } else if (layout.pattern === "table") {
            var table = node("table"), head = node("thead"), tr = node("tr");
            layout.slots.forEach(function (s) { tr.appendChild(node("th", "", s)); }); head.appendChild(tr); table.appendChild(head);
            var tbody = node("tbody");
            (business.required || []).slice(0, 3).forEach(function (s, i) {
                var row = node("tr"); layout.slots.forEach(function (_, col) {
                    row.appendChild(node("td", "", col === 0 ? s : "예시 · 자료 확인"));
                }); tbody.appendChild(row);
            }); table.appendChild(tbody); body.appendChild(table);
        } else {
            layout.slots.forEach(function (s, i) {
                var block = node("div", "ig-block");
                if (["flow", "timeline"].indexOf(layout.pattern) >= 0) block.appendChild(node("div", "ig-step", String(i + 1).padStart(2, "0")));
                block.appendChild(node("strong", "", s));
                block.appendChild(node("span", "", (business.required || [])[i] || "현재 자료로 확인"));
                if (layout.pattern === "screen" && i === 0) block.appendChild(node("small", "", "삽입 전 예시 영역 · 실제 제품 화면 아님"));
                body.appendChild(block);
            });
        }
        slide.appendChild(body);
        slide.appendChild(node("div", "ig-slide-footer", "가상 구성 예시 · 실제 자료로 교체 · 도식의 뜻과 관계를 비교하는 화면"));
        root.appendChild(slide);
        return slide;
    }
    // Plain-language guide (docs/styles/innergen/selection-guide-v41.json), fetched once.
    var GUIDE = null, guideWaiters = [];
    fetch("/api/selection-guide").then(function (r) { return r.ok ? r.json() : {}; }).then(function (g) {
        GUIDE = g || {}; guideWaiters.splice(0).forEach(function (fn) { fn(); });
    }).catch(function () { GUIDE = {}; });
    function guideRows(title, rows) {
        var box = node("div", "ig-guide-block"); box.appendChild(node("h4", "", title));
        var table = node("table", "ig-guide-table");
        rows.forEach(function (cells) {
            var tr = node("tr", ""); cells.forEach(function (text, i) { tr.appendChild(node(i ? "td" : "th", "", text)); });
            table.appendChild(tr);
        });
        box.appendChild(table); return box;
    }
    function fillGuide(body, family) {
        body.textContent = "";
        if (!GUIDE || !GUIDE.modes) { body.appendChild(node("p", "ig-caption", "안내를 불러오지 못했습니다.")); return; }
        var m = GUIDE.modes, d = GUIDE.designs, g = GUIDE.diagrams;
        body.appendChild(guideRows("자료 종류 · 누가 어떻게 보는 자료인가", [["자료 종류", "읽는 사람", "주로 담는 내용", "이렇게 만들어집니다"]].concat(
            m.items.map(function (x) { return [x.label, x.reader, x.topics.join(" · "), x.result]; }))));
        body.appendChild(guideRows("데이터 · 작업 방식", [["선택", "이럴 때", "결과"]].concat(
            m.data.concat(m.work).map(function (x) { return [x.label, x.when, x.result]; }))));
        body.appendChild(guideRows(d.title, [["디자인", "모양", "맞는 주제", "이럴 때", "맞지 않는 경우"]].concat(
            d.items.map(function (x) { return [x.label, x.shape, x.topics.join(" · "), x.when, x.avoid]; }))));
        var block = node("div", "ig-guide-block"); block.appendChild(node("h4", "", g.title));
        block.appendChild(node("p", "ig-caption", "먼저 내용이 어떤 관계인지 정하면 도식이 좁혀집니다: " + g.questions.map(function (q) { return q.label + "(" + q.ask + ")"; }).join(" / ")));
        var cards = node("div", "ig-guide-diagrams");
        g.items.concat(g.report_items || []).forEach(function (x) {
            var card = node("article", "ig-guide-diagram");
            {
                var img = node("img", ""); img.loading = "lazy"; img.alt = x.label + " 예시";
                img.src = "/api/diagram-preview/" + encodeURIComponent(family) + "/" + encodeURIComponent(x.id);
                img.addEventListener("error", function () { img.remove(); }); card.appendChild(img);
            }
            card.appendChild(node("strong", "", x.label));
            card.appendChild(node("p", "", x.one_line));
            card.appendChild(node("p", "", "맞는 주제: " + x.topics.join(" · ")));
            card.appendChild(node("p", "", "필요한 내용: " + x.needs));
            card.appendChild(node("p", "ig-guide-avoid", "피할 때: " + x.avoid));
            cards.appendChild(card);
        });
        block.appendChild(cards);
        block.appendChild(node("p", "ig-caption", "쪽마다 도식을 정하려면 아래 개요의 각 쪽에서 후보 3개 중에 고르세요. 디자인별 전체 사례는 도식 마스터북(PPTX)에 있습니다."));
        body.appendChild(block);
    }
    function guidePanel(state) {
        var panel = node("details", "ig-guide"); panel.open = Boolean(state.studio_guide_open);
        panel.appendChild(node("summary", "", "선택 안내 · 자료 종류·디자인·도식을 쉬운 말로 설명합니다"));
        var body = node("div", "ig-guide-body"); panel.appendChild(body);
        function fill() { if (panel.open) fillGuide(body, state.style_family || "innergen_basic"); }
        panel.addEventListener("toggle", function () { state.studio_guide_open = panel.open; fill(); });
        if (GUIDE) fill(); else guideWaiters.push(fill);
        return panel;
    }
    function mount(host, options) {
        var data = options.data, state = options.state, onChange = options.onChange;
        var root = node("section", "ig-studio"); root.setAttribute("aria-label", "이너젠 간편 선택");
        root.appendChild(node("h2", "", "① 디자인과 ② 자료 종류만 고르면 됩니다 · 도식은 아래 개요에서 쪽마다 그 쪽 내용으로 그린 후보 3개 중에 고릅니다"));
        root.appendChild(guidePanel(state));
        root.appendChild(node("p", "ig-caption", "① 디자인 · 색과 판형이 다릅니다. 카드 아래 줄이 쓰는 경우입니다."));
        var choices = node("div", "ig-design-choices");
        Object.keys(data.profiles).forEach(function (id) {
            var p = data.profiles[id], button = node("button", "ig-design", p.label);
            button.type = "button"; button.dataset.profile = id;
            button.setAttribute("aria-label", "디자인 선택: " + p.label);
            button.setAttribute("aria-pressed", String(state.style_family === id));
            button.disabled = !!options.locked;
            var stripe = node("span", "ig-stripe"); stripe.style.background = p.colors.primary;
            button.prepend(stripe);
            if (FAMILY_USE[id]) button.appendChild(node("small", "ig-design-use", FAMILY_USE[id]));
            var swatches = node("span", "ig-swatches"); swatches.setAttribute("aria-hidden", "true");
            [p.colors.primary, p.colors.accent, p.colors.panel].forEach(function (c) {
                if (!c) return; var dot = node("i"); dot.style.background = c; swatches.appendChild(dot);
            });
            button.appendChild(swatches);
            button.appendChild(node("small", "", p.canvas_pt.join(" × ") + " pt · " + p.font));
            button.addEventListener("click", function () { onChange("style_family", id); }); choices.appendChild(button);
        }); root.appendChild(choices);
        if (options.locked) root.appendChild(node("p", "ig-caption", "설치된 템플릿의 화면·글꼴은 유지합니다. 변경은 상세 설정에서 확인하세요."));
        var fields = node("div", "ig-fields");
        select(fields, "② 사업 성격", data.business_types, state.innergen_business_type, function (v) { onChange("innergen_business_type", v); }, false, HINTS.business);
        var purposeNow = state.innergen_report_type + "|" + state.style_delivery_mode, purposes = {};
        PURPOSES.forEach(function (row) {
            var pair = row[0].split("|");
            if (!data.report_types[pair[0]] || !data.modes[pair[1]]) return;
            if (options.locked && pair[1] !== state.style_delivery_mode) return;
            purposes[row[0]] = { label: row[1] };
        });
        if (!purposes[purposeNow]) {
            var rt = data.report_types[state.innergen_report_type] || {}, dm = data.modes[state.style_delivery_mode] || {};
            purposes[purposeNow] = { label: "직접 조합 · " + (rt.label || rt.label_ko || state.innergen_report_type) + " / " + (dm.label || dm.label_ko || state.style_delivery_mode) };
        }
        select(fields, "어떤 자료인가", purposes, purposeNow, function (v) { onChange("studio_purpose", v); }, false, HINTS.purpose);
        root.appendChild(fields);
        if (data.feedback_options) {
            var adjust = node("section", "ig-adjust"); adjust.setAttribute("aria-label", "결과물 조정 선택");
            adjust.appendChild(node("h3", "", "결과물 조정"));
            var adjustFields = node("div", "ig-fields");
            // Governing sentence count first; line count is no longer asked, governing size sits in the fine-tune block.
            var shown = data.feedback_options.filter(function (o) { return o.id !== "governing_lines" && o.id !== "governing_size"; });
            shown.sort(function (a, b) { return (a.id === "governing_mode" ? 0 : 1) - (b.id === "governing_mode" ? 0 : 1); });
            shown.forEach(function (opt) {
                var entries = {};
                if (opt.id === "font_family") {
                    entries.family_default = { label: opt.choices.family_default };
                    Object.keys(data.fonts || {}).forEach(function (id) { entries[id] = { label: data.fonts[id].label + " (" + data.fonts[id].family + ")" }; });
                } else {
                    // The server sends keys sorted; show the governing choices as one → two → multi.
                    var order = opt.id === "governing_mode" ? ["one", "two", "multi"].filter(function (id) { return opt.choices[id]; }) : Object.keys(opt.choices);
                    order.forEach(function (id) { entries[id] = { label: opt.choices[id] }; });
                }
                var current = state[opt.id] || (opt.id === "governing_mode" ? governingModeDefault(data, state.style_delivery_mode) : opt.default);
                select(adjustFields, opt.id === "governing_mode" ? "거버닝 메시지 문장 수" : opt.label, entries, current,
                    function (v) { onChange(opt.id, v); }, false, HINTS[opt.id]);
            });
            adjust.appendChild(adjustFields);
            adjust.appendChild(node("p", "ig-caption", "거버닝 메시지 문장 수: 한 문장(두 줄까지) · 두 문장(두 줄까지) · 여러 문장(도식 쪽만 3~4문장, 다섯 줄까지). 자료 종류를 바꾸면 추천값으로 따라가고, 직접 고른 값은 그대로 둡니다."));
            root.appendChild(adjust);
        }
        var catalog = data.consulting_structure;
        if (catalog) {
            var modeContract = catalog.mode_contracts[contentMode(state)];
            if (modeContract) {
            var modeInfo = node("div", "ig-mode-contract");
            modeInfo.appendChild(node("strong", "", modeContract.label + " · " + modeContract.question));
            modeInfo.appendChild(node("p", "", modeContract.modules.join(" → ")));
            modeInfo.appendChild(node("small", "", "자료 구성의 읽기 순서입니다. 실제 업무 절차를 뜻하지 않습니다.")); root.appendChild(modeInfo);
            }
            // A combination without a deck story skips this block; it must not stop the page.
            var story = catalog.experience && catalog.experience.deck_stories[state.style_delivery_mode + "|" + state.innergen_report_type];
            if (story) {
                var deck = node("details", "ig-deck-story"); deck.open = !!state.studio_story_open;
                deck.appendChild(node("summary", "", "도입부터 마무리까지 · " + story.label));
                var flow = node("div", "ig-story-flow");
                story.flow.forEach(function (text, i) { flow.appendChild(panel(["도입", "본문", "마무리"][i], text)); });
                deck.appendChild(flow);
                deck.appendChild(node("p", "", "빠뜨리지 않을 내용: " + story.must_have.join(" · ")));
                var bizNeeds = data.business_types[state.innergen_business_type];
                if (bizNeeds) deck.appendChild(node("p", "ig-business-needs", bizNeeds.label_ko + "에서 확인할 항목: " + bizNeeds.required.join(" · ")));
                deck.appendChild(node("small", "", story.note));
                deck.addEventListener("toggle", function () { state.studio_story_open = deck.open; }); root.appendChild(deck);
            }
            var otherGoal = node("details", "ig-other-goal");
            otherGoal.open = !!state.studio_goal_open;
            otherGoal.addEventListener("toggle", function () { state.studio_goal_open = otherGoal.open; });
            otherGoal.appendChild(node("summary", "", "더 세밀하게 고르기 · 보고 성격, 사용 방식, 거버닝 크기"));
            select(otherGoal, "보고 성격", data.report_types, state.innergen_report_type, function (v) { onChange("innergen_report_type", v); });
            select(otherGoal, "사용 방식", data.modes, state.style_delivery_mode, function (v) { onChange("style_delivery_mode", v); }, options.locked);
            select(otherGoal, "보여줄 내용(③과 같은 값)", catalog.goals, state.structure_goal || "auto", function (v) { onChange("structure_goal", v); },
                false, "추천 구조를 고르는 기준입니다. 현재: " + catalog.goals[effectiveGoal(state)].label);
            var gsizeOpt = (data.feedback_options || []).filter(function (o) { return o.id === "governing_size"; })[0];
            if (gsizeOpt) {
                var gsizes = {}; Object.keys(gsizeOpt.choices).forEach(function (id) { gsizes[id] = { label: gsizeOpt.choices[id] }; });
                select(otherGoal, gsizeOpt.label, gsizes, state.governing_size || gsizeOpt.default, function (v) { onChange("governing_size", v); },
                    false, "글자 크기와 따로 거버닝만 키우거나 줄일 때 씁니다.");
            }
            root.appendChild(otherGoal);
        }
        // Deck-wide structure is a fallback: each page picks its own diagram in the outline below, from candidates
        // drawn with that page's content. Kept folded unless the user opened it or already picked something here.
        var deck = node("details", "ig-deckwide");
        deck.appendChild(node("summary", "", "덱 전체 기본 구조 (선택) · 쪽별 도식을 고르지 않은 쪽에만 쓰입니다"));
        deck.open = Boolean(state.studio_deck_open || state.studio_layout_user || state.studio_show_all || state.studio_compare);
        deck.addEventListener("toggle", function () { state.studio_deck_open = deck.open; });
        if (catalog) {
            var intent = node("section", "ig-intent"); intent.setAttribute("aria-label", "보여줄 내용 선택");
            intent.appendChild(node("h3", "", "이 자료로 무엇을 보여주려 하나요?"));
            intent.appendChild(node("p", "ig-caption", "고르면 아래 기본 구조 3개가 바뀝니다. 쪽마다 쓰는 도식은 개요의 쪽별 도식 후보에서 고른 것이 먼저입니다."));
            var chips = node("div", "ig-intent-choices"), goalNow = state.structure_goal || "auto";
            INTENTS.forEach(function (row) {
                var goal = catalog.goals[row[0]]; if (!goal) return;
                var chip = node("button", "ig-intent-chip"); chip.type = "button"; chip.dataset.goal = row[0];
                chip.setAttribute("aria-pressed", String(goalNow === row[0]));
                chip.setAttribute("aria-label", "보여줄 내용: " + row[1]);
                chip.appendChild(node("strong", "", row[1]));
                chip.appendChild(node("span", "", row[2]));
                var shapes = (row[0] === "auto" ? catalog.goals[effectiveGoal(state)].layouts : goal.layouts || [])
                    .slice(0, 2).map(function (id) { return data.layouts[id] ? data.layouts[id].label : ""; }).filter(Boolean);
                if (shapes.length) chip.appendChild(node("small", "", "도식 예: " + shapes.join(" · ")));
                chip.addEventListener("click", function () { onChange("structure_goal", row[0]); });
                chips.appendChild(chip);
            });
            intent.appendChild(chips); deck.appendChild(intent);
        }
        var recs = recommended(data, state), available = state.studio_show_all ? Object.keys(data.layouts) : recs;
        if (available.indexOf(state.layout_choice) < 0) available.push(state.layout_choice);
        if (state.studio_show_all) {
            var search = node("input", "ig-search"); search.type = "search";
            search.placeholder = "구조 이름·설명으로 찾기"; search.setAttribute("aria-label", "구조 검색");
            search.value = state.studio_query || "";
            search.addEventListener("input", function () {
                var q = search.value.trim().toLowerCase(); state.studio_query = search.value;
                root.querySelectorAll(".ig-structure").forEach(function (card) { card.hidden = card.textContent.toLowerCase().indexOf(q) < 0; });
            }); deck.appendChild(search);
        }
        if (state.studio_layout_user && recs.indexOf(state.layout_choice) !== 0) {
            var kept = node("p", "ig-caption ig-layout-kept", "직접 고른 구조(" + data.layouts[state.layout_choice].label + ")를 유지합니다. 다른 문항을 바꿔도 바뀌지 않습니다. ");
            var back = node("button", "ig-layout-reset", "추천 구조로 되돌리기"); back.type = "button";
            back.setAttribute("aria-label", "추천 구조로 되돌리기");
            back.addEventListener("click", function () { onChange("studio_layout_user", false); });
            kept.appendChild(back); deck.appendChild(kept);
        }
        var layoutrow = node("div", "ig-structure-choices");
        available.forEach(function (id) {
            var item = data.layouts[id], b = node("button", "ig-structure", item.label);
            b.type = "button"; b.dataset.layout = id; b.setAttribute("aria-pressed", String(state.layout_choice === id));
            b.setAttribute("aria-label", "구조 선택: " + item.label);
            b.prepend(mini(item));
            if (recs.indexOf(id) >= 0) b.appendChild(node("span", "ig-rec-badge", "추천 " + (recs.indexOf(id) + 1)));
            b.appendChild(node("small", "", "이럴 때: " + item.purpose));
            if (item.required_evidence) b.appendChild(node("small", "ig-structure-needs", "필요한 내용: " + item.required_evidence.join(" · ")));
            if (state.studio_show_all && state.studio_query) b.hidden = b.textContent.toLowerCase().indexOf(state.studio_query.toLowerCase()) < 0;
            b.addEventListener("click", function () { onChange("layout_choice", id); }); layoutrow.appendChild(b);
        }); deck.appendChild(layoutrow);
        var all = node("button", "ig-all", state.studio_show_all ? "추천 구조만 보기" : "전체 구조 " + Object.keys(data.layouts).length + "개 보기");
        all.type = "button"; all.addEventListener("click", function () { onChange("studio_show_all", !state.studio_show_all); }); deck.appendChild(all);
        all.setAttribute("aria-label", "전체 구조 목록 전환"); all.setAttribute("aria-expanded", String(!!state.studio_show_all));
        var compare = node("button", "ig-compare-toggle", state.studio_compare ? "비교 접기" : "추천 3개 나란히 비교");
        compare.type = "button"; compare.setAttribute("aria-label", "추천 구조 비교 전환");
        compare.setAttribute("aria-expanded", String(!!state.studio_compare));
        compare.addEventListener("click", function () { onChange("studio_compare", !state.studio_compare); }); deck.appendChild(compare);
        if (state.studio_compare) {
            deck.appendChild(node("p", "ig-caption", "비교에서는 핵심 구조를 먼저 보여줍니다. 교육 보충 설명은 아래 큰 예시에서 확인할 수 있습니다."));
            var comparison = node("div", "ig-comparison");
            recs.forEach(function (id) {
                var item = data.layouts[id], card = node("section", "ig-comparison-card");
                card.dataset.compareLayout = id;
                card.appendChild(node("h3", "", item.label));
                card.appendChild(node("p", "", "이럴 때: " + item.purpose));
                preview(card, data, Object.assign({}, state, {layout_choice: id}), true);
                card.appendChild(node("p", "ig-comparison-caution", "필요한 자료: " + item.required_evidence.join(" · ")));
                var choose = node("button", "ig-comparison-choose", state.layout_choice === id ? "선택됨" : "이 구조 선택");
                choose.type = "button"; choose.setAttribute("aria-label", "비교에서 선택: " + item.label);
                choose.setAttribute("aria-pressed", String(state.layout_choice === id));
                choose.addEventListener("click", function () { onChange("layout_choice", id); }); card.appendChild(choose);
                comparison.appendChild(card);
            }); deck.appendChild(comparison);
        }
        var display = node("div", "ig-preview"); display.setAttribute("aria-live", "polite"); preview(display, data, state); deck.appendChild(display);
        var chosen = data.layouts[state.layout_choice];
        if (chosen.required_evidence) {
            var contract = node("div", "ig-choice-contract");
            contract.appendChild(node("strong", "", "이 구조에 필요한 자료"));
            contract.appendChild(node("p", "", chosen.required_evidence.join(" · ")));
            contract.appendChild(node("strong", "", "작성할 때 유지할 것"));
            contract.appendChild(node("p", "", chosen.protect.join(" · "))); deck.appendChild(contract);
        }
        root.appendChild(deck);
        var p = data.profiles[state.style_family], m = data.modes[state.style_delivery_mode];
        var typ = state.typography || {}, sizes = typ.sizes || {};
        function pt(value, fallback) { return value == null ? fallback : Math.round(Number(value) * .75 * 100) / 100; }
        root.appendChild(node("p", "ig-metrics", (typ.body && typ.body.cjk || p.font) + " · 제목 " + pt(sizes.title, m.pt.title) + "pt · 핵심 문장 " + pt(sizes.governing, m.pt.governing) + "pt · 본문 " + pt(typ.body_size, m.pt.body) + "pt · 표 " + pt(sizes.table, m.pt.table) + "pt · 열 간격 12pt"));
        select(root, "도식·그림 사용", data.media_modes, state.media_mode, function (v) { onChange("media_mode", v); }, false, HINTS.media_mode);
        if (catalog && catalog.experience) {
            var mediaPlan = catalog.experience.media_plans[state.media_mode];
            var media = node("section", "ig-media-plan"); media.dataset.mediaMode = state.media_mode;
            media.appendChild(node("h3", "", "선택하면 이렇게 구성됩니다"));
            var mediaExample = node("div", "ig-media-example");
            if (state.media_mode === "diagram" || state.media_mode === "mixed") {
                var diagram = panel("편집 가능한 도식", "자료 접수 → 항목 점검 → 검토 기록", "ig-media-diagram");
                mediaExample.appendChild(diagram);
            }
            if (state.media_mode === "search" || state.media_mode === "mixed") {
                mediaExample.appendChild(panel("원문 그림·실제 화면 배치", "확보한 원본 + 설명 번호 + 출처·버전·사용 조건", "ig-media-source"));
            }
            if (state.media_mode === "ai") {
                mediaExample.appendChild(panel("설명 삽화 배치", "생성 전 배치 예시 · 개념·장면을 시각화", "ig-media-illustration"));
            }
            media.appendChild(mediaExample); media.appendChild(node("p", "", mediaPlan.result));
            media.appendChild(node("p", "", "어울리는 용도: " + mediaPlan.use_when));
            media.appendChild(node("p", "", "필요한 자료: " + mediaPlan.inputs.join(" · ")));
            media.appendChild(node("p", "", "제작 순서: " + mediaPlan.steps.join(" → ")));
            media.appendChild(node("small", "", mediaPlan.limit));
            var sourceDefaults = data.media_modes[state.media_mode].image_usage.slice().sort().join("|");
            if (state.image_usage && state.image_usage.slice().sort().join("|") !== sourceDefaults) {
                media.appendChild(node("p", "ig-source-override", "상세 설정에서 다른 이미지 출처를 선택했습니다. 확정한 상세 설정이 제작에 우선합니다."));
            }
            root.appendChild(media);
        }
        root.appendChild(node("p", "ig-caption", data.media_modes[state.media_mode].description + " · 검색·생성은 장표 제작 단계에서 실행합니다."));
        if (state.innergen_report_type === "interim") root.appendChild(node("p", "ig-caption", "중간보고는 구성 제안입니다. 직접 해당하는 원본으로 확인된 자료는 없습니다."));
        root.appendChild(node("p", "ig-caption", "미리보기는 구조 예시이며 PPT 출력 검증을 대신하지 않습니다. 상세 설정의 변경값이 제작에 우선합니다."));
        host.appendChild(root); return root;
    }
    global.InnergenStudio = { mount: mount, apply: apply, recommended: recommended, preview: preview,
        effectiveGoal: effectiveGoal, contentMode: contentMode };
}(window));
