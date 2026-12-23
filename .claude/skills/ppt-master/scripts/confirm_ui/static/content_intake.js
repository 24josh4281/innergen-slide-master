/* PPT Master - Optional file-first intake and complete outline review. */
(function () {
    "use strict";
    var savedState = null, activeInfo = null, activeLang = "en";
    var pending = 0, pollTimer = null, uploadQueue = Promise.resolve(), redraw = [];
    var MAX_BYTES = 100 * 1024 * 1024;
    var ACCEPT = ".pptx,.ppt,.pdf,.docx,.doc,.xlsx,.xls,.xlsm,.csv,.tsv,.txt,.md,.json,.png,.jpg,.jpeg,.webp";
    var WORDS = {
        ko: {
            title: "파일이나 메모를 넣어주세요", intro: "파일만 넣어도 괜찮아요. 목차에 맞춰 내용을 정리할게요.",
            steps: ["목차", "자료", "개요 확인"], shared: "전체 자료", optional: "전달할 내용 (선택)",
            placeholder: "예: 자료 공백과 다음 회의의 결정 안건을 강조해주세요.",
            drop: "파일을 여기로 끌어놓으세요", browse: "파일 찾아보기", formats: "PPT · PDF · Excel · Word · 이미지 / 파일당 100MB",
            chapterInputs: "목차별로 따로 넣기 (선택)", toc: "추천 목차", tocHint: "목차 수정은 채팅으로 알려주세요.",
            empty: "기존 정보로 개요 보기", filled: "이 자료로 개요 보기", wait: "자료를 저장했어요. 슬라이드 개요를 기다리고 있어요.",
            waiting: "개요 준비 중", saving: "파일을 첨부하고 있어요", uploaded: "첨부됨", remove: "연결 해제",
            unsupported: "지원되지 않는 파일 형식입니다.", oversized: "파일당 100MB까지 첨부할 수 있어요.", blank: "빈 파일은 첨부할 수 없어요.",
            failed: "첨부 실패", zoneHint: "파일을 첨부 영역에 놓아주세요.", optionalHint: "추가 입력 없이도 기존 정보로 진행할 수 있어요.",
            review: "슬라이드 개요를 확인해주세요", reviewHint: "모든 장표를 검토하고, 수정이 있으면 채팅으로 알려주세요.",
            core: "핵심 메시지", body: "들어갈 내용", visual: "표현 방식", source: "근거·확인 상태", create: "이 개요로 PPT 제작"
        },
        en: {
            title: "Add files or a short note", intro: "Files alone are enough. The agent will organize them into the proposed chapters.",
            steps: ["Chapters", "Materials", "Review"], shared: "Project materials", optional: "A short note (optional)",
            placeholder: "For example: Focus on evidence gaps and decisions needed at the next meeting.",
            drop: "Drop files here", browse: "Browse files", formats: "PPT · PDF · Excel · Word · images / 100MB per file",
            chapterInputs: "Add to individual chapters (optional)", toc: "Proposed chapters", tocHint: "Request chapter changes in chat.",
            empty: "Outline with existing information", filled: "Outline with these materials", wait: "Materials saved. Waiting for the slide outline.",
            waiting: "Preparing outline", saving: "Attaching files", uploaded: "Attached", remove: "Remove association",
            unsupported: "Unsupported file type.", oversized: "The limit is 100MB per file.", blank: "Empty files cannot be attached.",
            failed: "Attachment failed", zoneHint: "Drop files inside an attachment area.", optionalHint: "Continue with existing information without adding anything.",
            review: "Review the complete slide outline", reviewHint: "Review every slide and request changes in chat.",
            core: "Core message", body: "Planned content", visual: "Visual treatment", source: "Evidence / status", create: "Create PPT from this outline"
        },
        zh: {
            title: "添加文件或简短说明", intro: "只提供文件也可以。我们会按目录整理内容。", steps: ["目录", "资料", "大纲确认"],
            shared: "整体资料", optional: "说明（可选）", placeholder: "例如：重点说明资料缺口和下次会议需决定的事项。",
            drop: "将文件拖到这里", browse: "浏览文件", formats: "PPT · PDF · Excel · Word · 图片 / 每个文件100MB",
            chapterInputs: "按章节单独补充（可选）", toc: "建议目录", tocHint: "请在聊天中提出目录修改。",
            empty: "用现有信息准备大纲", filled: "用这些资料准备大纲", wait: "资料已保存，正在等待逐页大纲。", waiting: "大纲准备中",
            saving: "正在添加文件", uploaded: "已添加", remove: "取消关联", unsupported: "不支持此文件格式。", oversized: "每个文件最多100MB。", blank: "不能添加空文件。",
            failed: "添加失败", zoneHint: "请将文件放入附件区域。", optionalHint: "无需补充也可以使用现有信息。",
            review: "确认完整逐页大纲", reviewHint: "请检查所有页面，并在聊天中提出修改。", core: "核心信息", body: "页面内容", visual: "表达形式", source: "依据与状态", create: "按此大纲制作PPT"
        },
        ja: {
            title: "資料または短いメモを追加", intro: "ファイルだけでも大丈夫です。目次に合わせて整理します。", steps: ["目次", "資料", "概要確認"],
            shared: "全体の資料", optional: "メモ（任意）", placeholder: "例：不足資料と次回会議の決定事項を強調してください。",
            drop: "ここにファイルをドロップ", browse: "ファイルを選択", formats: "PPT · PDF · Excel · Word · 画像 / 1ファイル100MB",
            chapterInputs: "章ごとに追加（任意）", toc: "推奨目次", tocHint: "目次の変更はチャットで伝えてください。",
            empty: "既存情報で概要を作成", filled: "この資料で概要を作成", wait: "資料を保存しました。スライド概要を待っています。", waiting: "概要を準備中",
            saving: "資料を添付中", uploaded: "添付済み", remove: "関連付けを解除", unsupported: "対応していない形式です。", oversized: "1ファイル100MBまでです。", blank: "空のファイルは添付できません。",
            failed: "添付失敗", zoneHint: "添付領域にファイルをドロップしてください。", optionalHint: "追加なしでも既存情報で進められます。",
            review: "全スライドの概要を確認", reviewHint: "すべてのスライドを確認し、変更はチャットで伝えてください。", core: "中心メッセージ", body: "掲載内容", visual: "表現方法", source: "根拠・状態", create: "この概要でPPT制作"
        }
    };
    var EDIT_WORDS = {
        ko: {hint: "장표마다 제목·핵심 메시지·내용을 바로 고치고, 더 넣고 싶은 내용을 적어 주세요. 입력은 자동 저장되고, 제작 버튼을 누르면 함께 반영됩니다.",
             title: "제목", core: "핵심 메시지", body: "들어갈 내용 (한 줄에 하나)", add: "이 장에 더 넣을 내용",
             addPh: "예: 최근 3년 추이 표, 담당 부서와 일정, 사례 사진 한 장", suggest: "추가 제안 (누르면 아래 칸에 들어갑니다)",
             overall: "전체 개요에 더할 내용 (선택)", overallPh: "예: 모든 장에 실무 체크포인트를 한 줄씩 넣어 주세요.",
             changed: "수정됨", reset: "원래대로", saving: "저장 중…", saved: "자동 저장됨 · 제작 버튼을 누르면 반영됩니다", failed: "자동 저장 실패: "},
        en: {hint: "Edit each slide's title, core message and content here, and note anything to add. Edits save automatically and apply when you create the PPT.",
             title: "Title", core: "Core message", body: "Planned content (one per line)", add: "Add to this slide",
             addPh: "e.g. a 3-year trend table, owner and timeline, one case photo", suggest: "Suggestions (click to add below)",
             overall: "Add to the whole outline (optional)", overallPh: "e.g. Add one practical checkpoint to every slide.",
             changed: "Edited", reset: "Reset", saving: "Saving…", saved: "Saved · applied when you create the PPT", failed: "Autosave failed: "},
        zh: {hint: "可直接修改每页的标题、核心信息和内容，并写下想补充的内容。输入会自动保存，点击制作时一并应用。",
             title: "标题", core: "核心信息", body: "页面内容（每行一项）", add: "本页补充内容",
             addPh: "例如：近三年趋势表、负责部门与日程", suggest: "补充建议（点击加入下方）",
             overall: "整体大纲补充（可选）", overallPh: "例如：每页加入一条实务检查点。",
             changed: "已修改", reset: "恢复", saving: "保存中…", saved: "已自动保存 · 制作时应用", failed: "自动保存失败："},
        ja: {hint: "各スライドのタイトル・中心メッセージ・内容をここで直接修正し、追加したい内容を書いてください。入力は自動保存され、制作時に反映されます。",
             title: "タイトル", core: "中心メッセージ", body: "掲載内容（1行に1項目）", add: "このスライドに追加",
             addPh: "例：直近3年の推移表、担当部署と日程", suggest: "追加の提案（クリックで下に追加）",
             overall: "概要全体への追加（任意）", overallPh: "例：全スライドに実務チェックポイントを1行ずつ。",
             changed: "修正済み", reset: "元に戻す", saving: "保存中…", saved: "自動保存済み · 制作時に反映", failed: "自動保存失敗："}
    };
    var reviewEdits = null, saveTimer = null;
    // Per-page diagram picks ({page: form id}); the form list comes from the selection guide.
    var diagramChoices = {}, diagramForms = [];
    fetch("/api/selection-guide").then(function (r) { return r.ok ? r.json() : {}; }).then(function (guide) {
        diagramForms = guide && guide.diagrams && guide.diagrams.items || [];
        Array.prototype.forEach.call(document.querySelectorAll("select.intake-page-diagram"), fillDiagramSelect);
    }).catch(function () {});
    function fillDiagramSelect(select) {
        var page = select.dataset.page;
        select.textContent = "";
        var auto = document.createElement("option"); auto.value = ""; auto.textContent = "도식: 자동 추천"; select.appendChild(auto);
        diagramForms.forEach(function (form) {
            var option = document.createElement("option"); option.value = form.id;
            option.textContent = form.label + " · " + form.one_line; select.appendChild(option);
        });
        select.value = diagramChoices[page] || "";
    }
    function diagramSelect(page) {
        var select = document.createElement("select"); select.className = "intake-page-diagram text-input";
        select.dataset.page = String(page); select.setAttribute("aria-label", "P" + page + " 도식 선택");
        fillDiagramSelect(select);
        select.addEventListener("change", function () {
            if (select.value) diagramChoices[String(page)] = select.value; else delete diagramChoices[String(page)];
        });
        return select;
    }
    // Per-page diagram candidates: each page's own title, core message and content drawn in the
    // two or three forms that fit it. Clicking one records it in diagramChoices; no click keeps
    // "auto" (the first, recommended one). The dropdown under the strip still lists every form.
    var PICK_WORDS = {
        ko: {head: "도식 후보", relation: "내용 관계", hint: "고르지 않으면 추천(첫 번째)으로 그립니다. 내용을 고치면 후보도 다시 그립니다.",
             best: "추천", picked: "선택함", lacks: "보강 필요", none: "후보를 만들 수 없습니다", governing: "거버닝",
             loading: "후보를 그리는 중…", all: "다른 도식(전체 목록)"},
        en: {head: "Diagram candidates", relation: "Relation", hint: "No pick keeps the recommended (first) one. Editing the content redraws them.",
             best: "Recommended", picked: "Picked", lacks: "Needs more content", none: "No candidate can be drawn", governing: "Key message",
             loading: "Drawing candidates…", all: "Other forms (full list)"}
    };
    var pickers = {}, pickerTimers = {};
    function pickWords(lang) { return PICK_WORDS[lang] || PICK_WORDS.en; }
    function currentPage(slide) {
        var cur = reviewEdits && reviewEdits.slides && reviewEdits.slides[String(slide.page)];
        return {title: cur ? cur.title : (slide.title || ""), core_message: cur ? cur.core_message : (slide.core_message || ""),
                content: cur ? lines(cur.content) : (slide.content || [])};
    }
    function diagramPicker(slide, lang) {
        var pw = pickWords(lang), page = String(slide.page);
        var wrap = node("div", null, "intake-diagram-picker"), head = node("p", pw.loading, "intake-diagram-head");
        var gov = node("ul", null, "intake-diagram-governing"), strip = node("div", null, "intake-diagram-strip");
        var more = node("label", null, "intake-diagram-more"), select = diagramSelect(slide.page);
        more.appendChild(node("span", pw.all, "intake-edit-label")); more.appendChild(select);
        wrap.appendChild(head); wrap.appendChild(gov); wrap.appendChild(strip); wrap.appendChild(more);
        function sync() {
            select.value = diagramChoices[page] || "";
            Array.prototype.forEach.call(strip.querySelectorAll("button"), function (button) {
                var on = diagramChoices[page] === button.dataset.form;
                button.setAttribute("aria-pressed", on ? "true" : "false");
                button.querySelector(".intake-diagram-tag").textContent = on ? pw.picked : (button.dataset.best ? pw.best : "");
            });
        }
        function paint(data) {
            head.textContent = pw.head + (data.relation ? " · " + pw.relation + ": " + data.relation + " (" + data.reason + ")" : "") + " — " + pw.hint;
            gov.textContent = "";
            (data.governing || []).forEach(function (finding) {
                gov.appendChild(node("li", pw.governing + " · " + finding.message, finding.level === "ERROR" ? "is-error" : "is-warn"));
            });
            strip.textContent = "";
            if (!(data.options || []).length) { strip.appendChild(node("p", data.reason || pw.none, "content-intake-note")); return; }
            data.options.forEach(function (option, index) {
                var button = node("button", null, "intake-diagram-option"); button.type = "button";
                button.dataset.form = option.form; if (index === 0) button.dataset.best = "1";
                var img = document.createElement("img"); img.alt = option.label; img.loading = "lazy";
                img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(option.svg);
                button.appendChild(img);
                var caption = node("span", null, "intake-diagram-caption");
                caption.appendChild(node("strong", option.label)); caption.appendChild(node("em", "", "intake-diagram-tag"));
                button.appendChild(caption); button.appendChild(node("small", option.one_line));
                if ((option.lacks || []).length) button.appendChild(node("small", pw.lacks + ": " + option.lacks[0], "intake-diagram-lacks"));
                button.addEventListener("click", function () {
                    if (diagramChoices[page] === option.form) delete diagramChoices[page]; else diagramChoices[page] = option.form;
                    (pickers[page] || []).forEach(function (other) { other.sync(); });
                    // A pick is a user change: it stops the auto-proceed countdown like any field edit.
                    wrap.dispatchEvent(new Event("change", {bubbles: true}));
                });
                strip.appendChild(button);
            });
            sync();
        }
        function load() {
            var body = currentPage(slide);
            body.family = window.PPTConfirmFamily ? window.PPTConfirmFamily() : "";
            send("/api/page-diagrams", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
                .then(paint).catch(function (error) { head.textContent = pw.none + ": " + error.message; });
        }
        select.addEventListener("change", sync);
        (pickers[page] = (pickers[page] || []).filter(function (other) { return document.body.contains(other.wrap); })).push({wrap: wrap, sync: sync, load: load});
        load();
        return wrap;
    }
    function refreshPicker(page, delay) {
        if (pickerTimers[page]) clearTimeout(pickerTimers[page]);
        pickerTimers[page] = setTimeout(function () { (pickers[page] || []).forEach(function (picker) { picker.load(); }); }, delay == null ? 900 : delay);
    }
    function editWords(lang) { return EDIT_WORDS[lang] || EDIT_WORDS.en; }
    function lines(text) { return String(text || "").split("\n").map(function (v) { return v.trim(); }).filter(Boolean); }
    function sameList(a, b) { return a.length === b.length && a.every(function (v, i) { return v === b[i]; }); }
    function collectEdits() {
        if (!reviewEdits) return null;
        var out = {slides: {}, overall: reviewEdits.overall.trim()};
        Object.keys(reviewEdits.slides).forEach(function (page) {
            var cur = reviewEdits.slides[page], base = reviewEdits.base[page], item = {};
            if (cur.title.trim() && cur.title.trim() !== base.title) item.title = cur.title.trim();
            if (cur.core_message.trim() && cur.core_message.trim() !== base.core_message) item.core_message = cur.core_message.trim();
            var body = lines(cur.content);
            if (body.length && !sameList(body, base.content)) item.content = body;
            if (cur.additions.trim()) item.additions = cur.additions.trim();
            if (Object.keys(item).length) out.slides[page] = item;
        });
        return out;
    }
    function scheduleSave(lang) {
        if (saveTimer) clearTimeout(saveTimer);
        var ew = editWords(lang);
        saveTimer = setTimeout(function () {
            status(ew.saving);
            send("/api/intake/review_edits", {method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({revision: reviewEdits.revision, edits: collectEdits()})
            }).then(function () { status(ew.saved); }).catch(function (error) { status(ew.failed + error.message); });
        }, 700);
    }
    function editorFor(slide, lang, row) {
        var ew = editWords(lang), page = String(slide.page);
        var base = reviewEdits.base[page], cur = reviewEdits.slides[page];
        var box = node("div", null, "intake-edit"), badge = node("span", ew.changed, "intake-edit-badge");
        var a = null;
        function mark() {
            row.classList.toggle("is-edited", Boolean(collectEdits().slides[page]));
            if (row.titleNode) row.titleNode.textContent = String(slide.page).padStart(2, "0") + " · " + (cur.title.trim() || base.title);
        }
        function field(label, key, multi, rows, placeholder) {
            var wrap = node("label", null, "intake-edit-field"), input = node(multi ? "textarea" : "input", null, "text-input");
            wrap.appendChild(node("span", label, "intake-edit-label"));
            if (multi) input.rows = rows; else input.type = "text";
            input.value = cur[key]; if (placeholder) input.placeholder = placeholder;
            input.setAttribute("aria-label", String(slide.page).padStart(2, "0") + " · " + label);
            input.addEventListener("input", function () { cur[key] = input.value; mark(); scheduleSave(lang); refreshPicker(page); });
            wrap.appendChild(input); box.appendChild(wrap); return input;
        }
        var t = field(ew.title, "title", false), c = field(ew.core, "core_message", true, 2);
        var b = field(ew.body, "content", true, Math.max(3, base.content.length + 1));
        var sugg = Array.isArray(slide.suggested_additions) ? slide.suggested_additions : [];
        if (sugg.length) {
            var chips = node("div", null, "intake-suggest"); chips.appendChild(node("span", ew.suggest, "intake-edit-label"));
            sugg.forEach(function (text) {
                var chip = node("button", "+ " + text, "intake-chip"); chip.type = "button";
                chip.addEventListener("click", function () {
                    if (cur.additions.indexOf(text) >= 0) return;
                    cur.additions = (cur.additions.trim() ? cur.additions.trim() + "\n" : "") + text;
                    a.value = cur.additions; mark(); scheduleSave(lang);
                });
                chips.appendChild(chip);
            });
            box.appendChild(chips);
        }
        a = field(ew.add, "additions", true, 2, ew.addPh);
        var reset = node("button", ew.reset, "intake-edit-reset"); reset.type = "button";
        reset.addEventListener("click", function () {
            cur.title = base.title; cur.core_message = base.core_message; cur.content = base.content.join("\n"); cur.additions = "";
            t.value = cur.title; c.value = cur.core_message; b.value = cur.content; a.value = ""; mark(); scheduleSave(lang);
            refreshPicker(page, 0);
        });
        var tools = node("div", null, "intake-edit-tools"); tools.appendChild(badge); tools.appendChild(reset); box.appendChild(tools);
        mark();
        return box;
    }
    function node(tag, text, cls) {
        var element = document.createElement(tag);
        if (text != null) element.textContent = String(text);
        if (cls) element.className = cls;
        return element;
    }
    function words(lang) { return WORDS[lang] || WORDS.en; }
    function send(url, options) {
        return fetch(url, options).then(function (response) {
            return response.json().then(function (value) {
                if (!response.ok) throw new Error(value.error || "Request failed");
                return value;
            });
        });
    }
    function status(text) {
        var host = document.getElementById("confirm-status");
        host.setAttribute("role", "status"); host.setAttribute("aria-live", "polite");
        host.textContent = text;
    }
    function state(info) {
        if (savedState && savedState.revision === info.view_revision) return savedState;
        savedState = {revision: info.view_revision, entries: {}, files: {}, errors: {}, submitted: false};
        (info.chapters || []).concat([{id: "shared"}]).forEach(function (chapter) {
            savedState.entries[chapter.id] = {chapter_id: chapter.id, text: "", attachments: []};
            savedState.errors[chapter.id] = [];
        });
        var prior = info.saved_response;
        ((prior && prior.files) || []).concat(info.pending_attachments || []).forEach(function (file) {
            savedState.files[file.id] = file;
        });
        if (prior && prior.revision === info.view_revision) {
            savedState.submitted = prior.status === "materials_submitted_not_approved";
            (prior.entries || []).forEach(function (entry) {
                if (savedState.entries[entry.chapter_id]) savedState.entries[entry.chapter_id] = JSON.parse(JSON.stringify(entry));
            });
        } else {
            (info.pending_attachments || []).forEach(function (file) {
                var entry = savedState.entries[file.chapter_id];
                if (entry && entry.attachments.indexOf(file.id) < 0) entry.attachments.push(file.id);
            });
        }
        return savedState;
    }
    function entries(data) {
        return Object.keys(data.entries).map(function (id) { return data.entries[id]; }).filter(function (entry) {
            return entry.text.trim() || entry.attachments.length;
        });
    }
    function refresh() {
        redraw.forEach(function (draw) { draw(); });
        if (!activeInfo) return;
        var w = words(activeLang), data = state(activeInfo), button = document.getElementById("btn-confirm");
        button.textContent = activeInfo.unified ? w.create : data.submitted ? w.waiting : entries(data).length ? w.filled : w.empty;
        button.disabled = pending > 0 || data.submitted || Boolean(activeInfo.approval_error);
        if (data.submitted) status(w.wait);
        else if (pending) status(w.saving + " · " + pending);
        else {
            var errors = Object.keys(data.errors).reduce(function (count, id) { return count + data.errors[id].length; }, 0);
            status(errors ? w.failed + " · " + errors : "");
        }
    }
    function steps(active, w) {
        var host = node("div", null, "intake-steps"); host.setAttribute("role", "list");
        w.steps.forEach(function (title, i) {
            var item = node("span", (i + 1) + "  " + title, i + 1 === active ? "is-active" : "");
            item.setAttribute("role", "listitem");
            if (i + 1 === active) item.setAttribute("aria-current", "step");
            host.appendChild(item);
        });
        return host;
    }
    function upload(selected, chapter, info) {
        var data = state(info), item = data.entries[chapter.id], w = words(activeLang);
        if (data.submitted) return;
        var valid = [];
        Array.prototype.slice.call(selected || []).forEach(function (file) {
            var extension = "." + file.name.split(".").pop().toLowerCase(), problem = null;
            if (ACCEPT.split(",").indexOf(extension) < 0) problem = w.unsupported;
            else if (file.size > MAX_BYTES) problem = w.oversized;
            else if (!file.size) problem = w.blank;
            if (problem) data.errors[chapter.id].push({name: file.name, message: problem});
            else valid.push(file);
        });
        pending += valid.length; refresh();
        valid.forEach(function (file) {
            uploadQueue = uploadQueue.then(function () {
                var body = new FormData();
                body.append("revision", info.view_revision); body.append("chapter_id", chapter.id); body.append("file", file);
                return send("/api/intake/upload", {method: "POST", body: body}).then(function (result) {
                    data.files[result.file.id] = result.file;
                    if (item.attachments.indexOf(result.file.id) < 0) item.attachments.push(result.file.id);
                }).catch(function (error) {
                    data.errors[chapter.id].push({name: file.name, message: error.message});
                }).finally(function () { pending -= 1; refresh(); });
            });
        });
    }
    function editor(chapter, info, w, shared) {
        var data = state(info), item = data.entries[chapter.id];
        var host = shared ? node("section", null, "intake-shared") : node("details", null, "intake-chapter");
        if (!shared) {
            host.appendChild(node("summary", chapter.title));
            if (chapter.purpose) host.appendChild(node("p", chapter.purpose, "content-intake-note"));
        }
        var zone = node("div", null, "intake-dropzone");
        zone.tabIndex = 0; zone.setAttribute("role", "group"); zone.setAttribute("aria-label", chapter.title + " · " + w.drop);
        zone.dataset.chapterId = chapter.id;
        var mark = node("span", "+", "intake-drop-mark"); mark.setAttribute("aria-hidden", "true"); zone.appendChild(mark);
        zone.appendChild(node("strong", w.drop));
        zone.appendChild(node("span", w.formats, "intake-drop-formats"));
        var files = node("input", null, "intake-file-input"); files.type = "file"; files.multiple = true; files.accept = ACCEPT;
        files.setAttribute("aria-label", chapter.title + " · " + w.browse);
        var browse = node("button", w.browse, "intake-browse"); browse.type = "button";
        browse.addEventListener("click", function () { files.click(); });
        zone.addEventListener("keydown", function (event) {
            if (event.target === zone && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); if (!data.submitted) files.click(); }
        });
        zone.appendChild(browse); zone.appendChild(files); host.appendChild(zone);
        files.addEventListener("change", function () { var chosen = Array.prototype.slice.call(files.files || []); files.value = ""; upload(chosen, chapter, info); });
        var depth = 0;
        function fileDrag(event) { return event.dataTransfer && Array.prototype.indexOf.call(event.dataTransfer.types || [], "Files") >= 0; }
        zone.addEventListener("dragenter", function (event) {
            if (!fileDrag(event)) return; event.preventDefault(); event.stopPropagation();
            if (!data.submitted) { depth += 1; zone.classList.add("is-dragging"); }
        });
        zone.addEventListener("dragover", function (event) {
            if (!fileDrag(event)) return; event.preventDefault(); event.stopPropagation();
            event.dataTransfer.dropEffect = data.submitted ? "none" : "copy";
        });
        zone.addEventListener("dragleave", function (event) {
            event.stopPropagation(); depth = Math.max(0, depth - 1); if (!depth) zone.classList.remove("is-dragging");
        });
        zone.addEventListener("drop", function (event) {
            event.preventDefault(); event.stopPropagation(); depth = 0; zone.classList.remove("is-dragging");
            if (event.dataTransfer && !data.submitted) upload(event.dataTransfer.files, chapter, info);
        });
        var list = node("ul", null, "intake-file-list"); host.appendChild(list);
        var errors = node("div", null, "intake-upload-errors"); errors.setAttribute("role", "status"); host.appendChild(errors);
        function drawFiles() {
            list.replaceChildren();
            item.attachments.forEach(function (id) {
                var file = data.files[id], li = node("li"), name = file ? file.name : id;
                var badge = node("span", name.split(".").pop().toUpperCase(), "intake-file-badge"); badge.setAttribute("aria-hidden", "true");
                var label = node("span", name, "intake-file-name"); label.title = name;
                var remove = node("button", "×", "intake-remove"); remove.type = "button";
                remove.setAttribute("aria-label", w.remove + " · " + name); remove.disabled = data.submitted;
                remove.addEventListener("click", function () { item.attachments = item.attachments.filter(function (value) { return value !== id; }); refresh(); });
                li.appendChild(badge); li.appendChild(label); li.appendChild(node("span", w.uploaded, "intake-file-status")); li.appendChild(remove); list.appendChild(li);
            });
            errors.replaceChildren();
            data.errors[chapter.id].forEach(function (failure, index) {
                var row = node("div", null, "intake-upload-error"), dismiss = node("button", "×", "intake-remove");
                row.appendChild(node("span", failure.name + " · " + failure.message));
                dismiss.type = "button"; dismiss.setAttribute("aria-label", w.remove + " · " + failure.name);
                dismiss.disabled = data.submitted;
                dismiss.addEventListener("click", function () { data.errors[chapter.id].splice(index, 1); refresh(); });
                row.appendChild(dismiss); errors.appendChild(row);
            });
            files.disabled = data.submitted; browse.disabled = data.submitted;
            zone.classList.toggle("is-locked", data.submitted); zone.tabIndex = data.submitted ? -1 : 0;
        }
        redraw.push(drawFiles); drawFiles();
        if (info.unified) return host;
        var noteLabel = node("label", w.optional), notes = node("textarea", null, "text-input intake-notes");
        notes.rows = shared ? 2 : 3; notes.value = item.text;
        notes.placeholder = chapter.input_hint || (shared ? w.placeholder : (chapter.requests || [])[0] || w.placeholder);
        notes.setAttribute("aria-label", chapter.title + " · " + w.optional); notes.disabled = data.submitted;
        notes.addEventListener("input", function () { item.text = notes.value; refresh(); });
        noteLabel.appendChild(notes); host.appendChild(noteLabel);
        return host;
    }
    function poll(info, onUpdate) {
        if (pollTimer) clearTimeout(pollTimer);
        pollTimer = setTimeout(function () {
            send("/api/recommendations", {cache: "no-store"}).then(function (payload) {
                var next = payload.content_intake || {};
                if (next.phase === "review" || (next.view_revision && next.view_revision !== info.view_revision)) { onUpdate(payload); return; }
                poll(info, onUpdate);
            }).catch(function (error) { status(error.message); poll(info, onUpdate); });
        }, 1800);
    }
    function renderMaterials(host, info, lang, onUpdate) {
        activeInfo = info; activeLang = lang; redraw = [];
        var w = words(lang), data = state(info), card = node("section", null, "content-intake intake-materials");
        card.appendChild(steps(2, w));
        if (info.title) card.appendChild(node("p", info.title, "intake-context"));
        card.appendChild(node("h2", w.title)); card.appendChild(node("p", w.intro, "intake-intro"));
        var layout = node("div", null, "intake-workspace"), main = node("div", null, "intake-main");
        main.appendChild(editor({id: "shared", title: w.shared}, info, w, true));
        var toc = node("aside", null, "intake-toc"); toc.appendChild(node("h3", w.toc));
        var list = node("ol"); (info.chapters || []).forEach(function (chapter) { list.appendChild(node("li", chapter.title)); }); toc.appendChild(list);
        toc.appendChild(node("p", w.tocHint, "content-intake-note")); layout.appendChild(main); layout.appendChild(toc); card.appendChild(layout);
        var more = node("details", null, "intake-detail"); more.appendChild(node("summary", w.chapterInputs));
        (info.chapters || []).forEach(function (chapter) { more.appendChild(editor(chapter, info, w, false)); }); card.appendChild(more);
        card.appendChild(node("p", w.optionalHint, "intake-optional-hint")); host.appendChild(card); refresh();
        if (data.submitted && onUpdate) poll(info, onUpdate);
        return data.submitted ? w.waiting : entries(data).length ? w.filled : w.empty;
    }
    function renderReview(host, info, lang) {
        activeInfo = info.unified ? info : null; activeLang = lang; redraw = [];
        if (pollTimer) clearTimeout(pollTimer);
        var w = words(lang), card = node("section", null, "content-intake intake-review");
        if (!info.unified) card.appendChild(steps(3, w));
        card.appendChild(node("h2", info.unified ? (lang === "ko" ? "전체 개요 요약" : "Outline summary") : w.review + " (" + (info.slides || []).length + ")"));
        var ew = editWords(lang);
        card.appendChild(node("p", info.unified ? (lang === "ko" ? "쪽별 들어갈 내용을 확인하고, 바꿀 쪽은 아래 수정 요청에 쪽 번호와 함께 적어 수정 요청, 추가 자료, 디자인을 한 번에 제출하세요." : "Review the summary and submit changes, files and design together.") : ew.hint, "intake-intro"));
        if (!reviewEdits || reviewEdits.revision !== info.view_revision) {
            reviewEdits = {revision: info.view_revision, base: {}, slides: {}, overall: ""};
            var saved = info.saved_edits || {}, savedSlides = saved.slides || {};
            (info.slides || []).forEach(function (slide) {
                var page = String(slide.page), prior = savedSlides[page] || {};
                reviewEdits.base[page] = {title: slide.title, core_message: slide.core_message, content: (slide.content || []).slice()};
                reviewEdits.slides[page] = {title: prior.title || slide.title, core_message: prior.core_message || slide.core_message,
                    content: (prior.content || slide.content || []).join("\n"), additions: prior.additions || ""};
            });
            reviewEdits.overall = saved.overall || "";
        }
        if (info.unified) {
            var summary = node("ol", null, "intake-summary");
            (info.chapters || []).forEach(function (chapter) {
                var item = node("li"); item.appendChild(node("h3", chapter.title));
                var messages = (info.slides || []).filter(function (slide) { return slide.chapter_id === chapter.id; }).map(function (slide) { return slide.core_message; });
                item.appendChild(node("p", chapter.summary || chapter.purpose || messages.slice(0, 2).join(" ")));
                // Read-only per-page plan: which content goes on each page. Edits go in the overall box below.
                var pages = node("ul", null, "intake-pages");
                (info.slides || []).filter(function (slide) { return slide.chapter_id === chapter.id; }).forEach(function (slide) {
                    var row = node("li", null, "intake-page");
                    row.appendChild(node("strong", (lang === "ko" ? "P" : "P") + String(slide.page).padStart(2, "0") + " · " + slide.title));
                    if (slide.core_message) row.appendChild(node("span", slide.core_message, "intake-page-message"));
                    if ((slide.content || []).length) {
                        var bullets = node("ul", null, "intake-page-content");
                        slide.content.forEach(function (text) { bullets.appendChild(node("li", text)); });
                        row.appendChild(bullets);
                    }
                    if (slide.visual) row.appendChild(node("em", (lang === "ko" ? "표현: " : "Visual: ") + slide.visual, "intake-page-visual"));
                    row.appendChild(diagramPicker(slide, lang));
                    pages.appendChild(row);
                });
                if (pages.childNodes.length) item.appendChild(pages);
                summary.appendChild(item);
            });
            card.appendChild(summary);
        }
        var chapterTitles = {}; (info.chapters || []).forEach(function (chapter) { chapterTitles[chapter.id] = chapter.title; });
        (info.unified ? [] : info.slides || []).forEach(function (slide) {
            var row = node("article", null, "intake-slide");
            row.appendChild(node("p", chapterTitles[slide.chapter_id] || slide.chapter_id, "content-intake-note"));
            // title, core message and content are shown in the editable fields below
            var heading = node("h3", String(slide.page).padStart(2, "0") + " · " + reviewEdits.slides[String(slide.page)].title);
            row.appendChild(heading); row.titleNode = heading;
            var meta = node("div", null, "intake-slide-meta"); meta.appendChild(node("p", w.visual + ": " + slide.visual));
            meta.appendChild(node("p", w.source + ": " + slide.source_summary, "content-intake-note")); row.appendChild(meta);
            row.appendChild(editorFor(slide, lang, row)); row.appendChild(diagramPicker(slide, lang)); card.appendChild(row);
        });
        var overall = node("label", null, "intake-edit-field intake-edit-overall"), overallInput = node("textarea", null, "text-input");
        overall.appendChild(node("span", info.unified && lang === "ko" ? "수정 사항 / 추가로 넣을 내용" : ew.overall, "intake-edit-label")); overallInput.rows = 3;
        overallInput.placeholder = ew.overallPh; overallInput.value = reviewEdits.overall;
        overallInput.addEventListener("input", function () { reviewEdits.overall = overallInput.value; scheduleSave(lang); });
        overall.appendChild(overallInput); card.appendChild(overall);
        if (info.approval_error) card.appendChild(node("p", info.approval_error, "intake-error"));
        (info.limitations || []).forEach(function (value) { card.appendChild(node("p", value, "content-intake-note")); });
        Object.keys(info.omitted_chapters || {}).forEach(function (id) { card.appendChild(node("p", id + ": " + info.omitted_chapters[id], "content-intake-note")); });
        if (info.unified) {
            card.appendChild(node("h2", lang === "ko" ? "추가 자료 입력 (선택)" : "Additional files (optional)"));
            card.appendChild(editor({id: "shared", title: w.shared}, info, w, true));
        }
        host.appendChild(card); return w.create;
    }
    function submitMaterials(info, lang, onUpdate, onSubmitted) {
        var w = words(lang), data = state(info), button = document.getElementById("btn-confirm");
        if (pending || data.submitted) { refresh(); return; }
        button.disabled = true;
        var selected = entries(data);
        send("/api/intake/materials", {method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({revision: info.view_revision, additional_information: selected.length ? "yes" : "no", entries: selected})
        }).then(function () {
            data.submitted = true;
            document.querySelectorAll(".intake-materials input, .intake-materials textarea, .intake-materials button").forEach(function (element) { element.disabled = true; });
            refresh(); status(w.wait);
            if (onSubmitted) onSubmitted();
            else poll(info, onUpdate);
        }).catch(function (error) { button.disabled = false; status(error.message); });
    }
    // Prevent browser navigation when a file misses the drop area. Text drags remain normal.
    ["dragover", "drop"].forEach(function (type) {
        document.addEventListener(type, function (event) {
            if (!document.body.classList.contains("intake-focus") || !event.dataTransfer || Array.prototype.indexOf.call(event.dataTransfer.types || [], "Files") < 0) return;
            event.preventDefault();
            if (type === "drop" && activeInfo) status(words(activeLang).zoneHint);
        });
    });
    window.PPTContentIntake = {
        renderMaterials: renderMaterials, renderReview: renderReview, submitMaterials: submitMaterials,
        reviewEdits: function () {
            var e = collectEdits();
            return e && (e.overall || Object.keys(e.slides).length) ? e : null;
        },
        diagramChoices: function () { return Object.keys(diagramChoices).length ? JSON.parse(JSON.stringify(diagramChoices)) : null; },
        // The design family changed: the candidates are redrawn in it.
        refreshDiagrams: function () { Object.keys(pickers).forEach(function (page) { refreshPicker(page, 0); }); },
        selectedMaterials: function () { return activeInfo ? entries(state(activeInfo)) : []; },
        isBusy: function () { return pending > 0 || Boolean(activeInfo && savedState && savedState.submitted); },
        // What the user has added so far; the auto-proceed countdown stops when it changes.
        materialsSnapshot: function () {
            if (!activeInfo) return "";
            var data = state(activeInfo);
            return JSON.stringify({entries: entries(data), pending: pending, submitted: data.submitted});
        }
    };
})();
