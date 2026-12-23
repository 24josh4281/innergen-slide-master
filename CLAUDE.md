# CLAUDE.md

Project entry point for Claude Code. Skills live in `.claude/skills/` (main: `ppt-master/`) and are auto-discovered.

## Hosts and environment (cross-harness)

- [`AGENTS.md`](AGENTS.md) (Codex) and [`GEMINI.md`](GEMINI.md) (Gemini CLI) treat this file as SSOT and only add enforcement; edits here need no mirroring. `.codex/skills/` and `.gemini/skills/` are **generated** stubs: after editing any `.claude/skills/<name>/SKILL.md` frontmatter run `python3 .claude/skills/ppt-master/scripts/sync_codex_stubs.py` (never hand-edit stubs; `preflight.py` fails while they are stale). Skill content lives only in `.claude/skills/`. Never add a shared `.agents/skills/` set (both hosts scan it and it would shadow the per-host sets).
- Python: when `.venv/` exists use its interpreter (`.venv\Scripts\python.exe` / `.venv/bin/python`). Run with `PYTHONUTF8=1` (set in `.claude/settings.json`; cp949 consoles crash on Korean). Read PDFs with PyMuPDF (`fitz`).
- Install / "가상환경 설정해줘" / "설치 점검해줘" / "최신으로 업데이트해줘": follow [`docs/agent-setup-requests.md`](docs/agent-setup-requests.md) exactly (clone branch `slide-master`, run root `setup.ps1` / `setup.sh`, relay the `설치 결과` block in plain Korean, never enter credentials for the user).

## Route before full-load (mandatory)

For a presentation request, first read [`routing.md`](.claude/skills/ppt-master/workflows/routing.md), select the route there, then read only the selected owner(s) in full. Do not preload the main SVG skill for a direct-PPTX route. For a repository edit, read the owner of the contract being changed. `routing.md` owns the complete matrix and wins over this summary.

| Selected family | Full execution owner(s) |
|---|---|
| New SVG-authored deck or PPTX re-architecture | [`ppt-master/SKILL.md`](.claude/skills/ppt-master/SKILL.md) |
| Existing PPTX, strict 1:1 wording/page preservation with visual redesign | [`beautify-pptx.md`](.claude/skills/ppt-master/workflows/beautify-pptx.md), then the main skill only at its explicit shared-SVG handoff |
| Raw PPTX template plus new material/topic | [`ppt-template-fill/SKILL.md`](.claude/skills/ppt-template-fill/SKILL.md) only |
| Finished PPTX, stable visible content/layout, add notes/audio/timing/transitions | [`native-enhance-pptx/SKILL.md`](.claude/skills/native-enhance-pptx/SKILL.md), then its required execution workflow |
| Reusable template creation or another standalone workflow | The selected workflow ([`workflows/index.md`](.claude/skills/ppt-master/workflows/index.md)); load another owner only at an explicit handoff |

An ambiguous PPTX optimization request stays in the router until its one discriminator question resolves 1:1 beautify vs re-architectable source; load neither full owner before that answer.

Main SVG pipeline: `Source Document → Create Project → [Template] → Strategist confirmation stage → [Image_Generator] → Executor Live Preview → Quality Check → Post-processing → Export PPTX`.

## Ownership and boundaries

- The selected skill or workflow owns its confirmations, preflight, validation, recovery, export and completion gates; this file adds none. Shared scripts do not transfer gate ownership between SVG and direct-PPTX families. Topic research, template creation and post-route workflows load the next owner only at a declared handoff.
- This is a workflow/skill package, not an app: do not assume `.worktrees/`, `tests/` or mandatory branch setup unless asked. On conflict with a generic coding skill, the selected repo-local owner wins (the main `ppt-master/SKILL.md` only when routing chose the main SVG family or an explicit shared-SVG handoff).

## Font policy (install-local, standing preference)

- Every SVG-authored deck uses **Pretendard** (stack `Pretendard, "Malgun Gothic", sans-serif`; intermediate weights by installed names such as `"Pretendard SemiBold"`). Hierarchy comes from weight/size; do not propose other families unless the user asks in the current conversation. Direct-PPTX routes keep source fonts unless their owner says otherwise. Contract: [`strategist.md §g`](.claude/skills/ppt-master/references/strategist.md).
- **INNerGEN families** (user decision 2026-10-14; named by colour/shape since 2026-12-04, old names stay aliases):
  - IBM Plex Sans KR — 이너젠 네이비 헤더 `innergen_basic` (옛 오리지널, all frames since 2026-11-08, no Malgun Gothic fallback); 이너젠 라임 포인트 `innergen_business` (옛 뉴 · 사업/회사 소개·뉴비즈, 16:9 `ppt169s`); 이너캐리 `innercarry`.
  - Pretendard — 이너젠 다크 커버 `innergen_lecture` (옛 뉴 · 교육/강의); 이너젠 블루 바 `innergen_final_report` (16:9 최종보고 판형, template `templates/decks/innergen_final_report/`, QA `--family innergen_final_report`).
  - Compact density is the default (governing ≤18pt on one line, body 13pt = 17.33px since 2026-10-22). NanumSquare Neo / NanumSquare / NanumSquareRound / Noto Sans CJK KR are user-selectable via the Confirm UI `font_family` option (catalog: `docs/styles/innergen/design-standard-v17.json` rev.22).
- Bundled fonts (SIL OFL): `.claude/skills/ppt-master/assets/fonts/{Pretendard,IBMPlexSansKR,NanumSquareNeo}/`; install user-level with `python3 .claude/skills/ppt-master/scripts/install_fonts.py`. PPTX does not embed fonts — other machines need them installed.

## User standing rules

- **반복 지적 사항 = QA ERROR (2026-11-22)** — before authoring any INNerGEN deck read [`recurring-feedback-v37.md`](docs/styles/innergen/recurring-feedback-v37.md): equal governing margins; a governing line that states subject + judgement + evidence (not a label); body filled down to the source line; TOC as a full-height table; native tables with text in cells; card text inside shapes as one text object; divider = full TOC with the current chapter highlighted.
  - `innergen_qaqc.py` runs `content_balance_check.py` in the same gate and fails on C09·C10·G09·G10·G11·O03·O04·S05·CB02·CB03·CB07·CB08·CB09·CB11·CB12·CB13·CB15·CB16–CB22·W01·N30.
  - Newest codes: G10 governing that narrates the page; G11 body text larger than the governing; S05 too many diagram-less pages; CB13 side-by-side box edges off by 1–6 px; CB15 card heading and body in one shape/text or centred together (split into a top heading shape + a body shape filled by line spacing); CB16 (2026-12-08) table/text that PowerPoint draws taller than laid out and runs into another shape (measured on the latest `exports/*.pptx`; export and `inject_pptx` fit table rows inside the frame). CB18–CB20 (2026-12-10) sizes/spacing off the 0.5pt grid, table cells not centred, text-box/cell insets not one equal 0.1cm on all sides; W01 non-business wording (`business-wording-v38.json`). CB21 table rows/columns not even or a body column off its alignment (same 1–2 lines centred, descriptions left); CB22 enlarged text above the governing or deck body + 2pt; O04 also catches card columns/bands built from separate shapes (make them native tables). Export wraps table text with measured glyph widths and widens a column (or pulls one companion word) so no single word is left alone, without early breaks. S06 (2026-12-11) learning objectives, check questions or self-tests in an explainer deck; N30 also judged by content (a big chapter number plus a few lines), not only the file name; O05 (WARN) visible SVG table text differing from its `<metadata>`; N46 (WARN) deadlines, decision requests or next steps in final/reference/explainer decks; W01 (WARN) version numbers of other deliverables. Since 2026-12-13 T04 (same title on 3+ pages, TOC pages excluded) is ERROR, and C09/C10 also run on the blue-bar family and the CDP-KSSB wrappers as WARN. Pass `--family` and `--deck-type` on every run. Details and history live in the v37 doc.
  - Trial runs use `--no-write`. CB06 (per-line text objects) stays WARN; `content_balance_check.py --fix` can break dense table/diagram pages, so back up `svg_output` and render-check after it.
  - Never export with an ERROR left, and never build INNerGEN decks with an ad-hoc builder that skips this gate.
- **장 간지 = 전체 목차 + 현재 장 강조 (2026-11-19)** — every chapter divider re-inserts the full TOC page (same chapter/section wording and page ranges) with only the current chapter highlighted and the others greyed. Never use the single-chapter divider templates (`03*_chapter_*`) or a big-number + section-list divider. Merge TOC wording so chapter and section titles do not repeat. QA: ERROR N30. Details: [`content-principles-v32.md`](docs/styles/innergen/content-principles-v32.md) §3.3.
- **벤치마킹은 CDP 문항 번호 기준 (2026-11-19)** — organise and label CDP benchmarking pages by official CDP question numbers (e.g. 2.2.2, 4.1.2, 7.53.1), never our own numbering (K1, S4, M1…); KSSB paragraphs may appear as a mapping column.
- **Report diagrams** — for kickoff, interim and final reports apply [`report-diagrams-v30.md`](docs/styles/innergen/report-diagrams-v30.md) when planning schedules, procedures, detailed status and scope. Read the reference pages, reuse their structural relationships, and keep source/page/hash plus actual output feedback for later work. A reference index is not visual review or model retraining. Keep the selected route, current content and confirmed design values.
- **Editable reduction equations** — for reduction projects, scenario equations and monitoring-parameter symbols stay native editable Office Math in Word and PPT (`m:oMath`, PPT `a14:m`); PNG, outline shapes or plain text alone do not qualify, and this overrides the generic formula-PNG default. Use the same source formulas in both formats; verify equation structure, parameter/unit mapping and actual rendering/editing separately from calculation correctness. Word methodology/business plan: `office_equations.py docx --kind methodology|business_plan`, or `inject-docx` on the user's own draft (see the v30 doc). Preserve originals; never invent methodology, coefficients or results. Rough-text formulas, auto symbol/monitoring tables, KCS or 환경부 외부사업 form, web editor: skill [`reduction-equations`](.claude/skills/reduction-equations/SKILL.md).

## Repository conventions

- When editing prompt files under `.claude/skills/ppt-master/references/`, Python under `.claude/skills/ppt-master/scripts/`, or any other code/prose, follow the matching style rule in [`docs/rules/`](docs/rules/).
- Markdown under `.claude/skills/ppt-master/workflows/`, `.claude/skills/ppt-master/references/` and `docs/` is single-language per directory; new files mirror their siblings' language. Chat replies are unaffected.
- Directories under `.claude/skills/ppt-master/`: `references/` (roles, specs), `scripts/` (tools; topic docs in `scripts/docs/`), `templates/` (layouts, charts, icons, brand presets), `workflows/` (standalone workflows). Repo root: `docs/` (user docs; style rules in `docs/rules/`), `projects/` (user project workspace).
