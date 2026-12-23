# Confirm UI — Strategist Confirmation Stage Page

> The interactive, visual surface for SKILL.md Step 4 (the Strategist confirmation stage). Enumerable fields list **all** options from a catalog with the AI's recommendation badged; generative fields (color, typography, generated-image style) show **≥3** AI candidates (creative recommendations always offer real choice — same rule as the h.5 image strategy; fewer only on the honest-shortfall exception, with a stated reason). Fields whose universe is open (canvas, mode, visual style, icons) also get a **Custom** box; image usage is a multi-select source list plus a free-text `image_notes` box. Fully closed fields (the Stage-1 template card, template adherence when a deck/layout template is active or a deck card is selected, AI source when applicable, formula policy, generation mode, refine spec) do not. The AI writes its recommendation to `recommendations.json`; the user's final choices are written back to `result.json` for the AI to read. On confirm the page saves the result and shuts the server down (auto-close). The chat path is always a valid fallback — if the browser cannot open (remote / headless / web host), the AI presents the same confirmation bundle in chat.

## Authority and Scope

| Concern | Owner |
|---|---|
| Step 4 gate and pipeline order | `SKILL.md` |
| Confirm UI schema | This document |
| Single-pass vs staged field membership | This document |
| Server launch / wait / shutdown behavior | This document |
| Port and lock behavior | This document |
| Chat fallback equivalence | This document |
| Confirmed-value precedence | `SKILL.md` plus this document's `result.json` contract |

**Hard rule**: Keep detailed Confirm UI behavior here. `SKILL.md` may summarize the orchestration, but it should not duplicate the full JSON schema, catalog behavior, or launcher lifecycle.

**Fallback rule**: Browser failure never cancels Step 4. Re-check `result.json` once, then use the chat confirmation path with the same single-bundle semantics (staged in chat only when the user asked for the staged flow).

## Adaptive Content Summary (v26)

`recommendations.json` may include an optional `content_intake` object at the
top level. Stage 1 and single-pass confirmation show this compact read-only
summary before design choices; old payloads remain unchanged. Agent-authored
content is rendered as text, never executed as HTML.

| Field | Shape and use |
|---|---|
| `revision` | Brief/plan fingerprint; review provenance, not a source-verification status |
| `title` | Localized summary heading |
| `known` | Array of concise confirmed-context strings; not inferred facts |
| `outline` | One recommended chapter sequence; agent may refine catalog chapter labels |
| `key_slides` | Representative slide purposes/structures |
| `gaps` | Remaining assumptions or material gaps; resolve critical gaps before final plan review |
| `sources` | Read-coverage/source-location strings, collapsed by default |
| `note` | Proposed-outline and reconciliation notice |

Write this from the reviewed intake plan plus the agent's actual source synthesis,
not merely from file names. Ask missing information in chat first. This card adds
no dropdown, questionnaire, popup or new confirmation gate. It is a proposed
content view; the Strategist reconciles changed anchors and transcribes the final
reviewed outline into §IX. In staged mode retain `content_intake` in the author's
next recommendations payload when its summary is still relevant.

## Unified outline, files and design (default, 2026-10-25)

For new main-SVG projects, author the proposed outline FIRST, then launch ONE
single-pass page with `content_intake.phase: "review"`, `unified: true`, complete
`chapters` and `slides`, and all design recommendations. Omit top-level `stage`
and `next_step`. Supply each chapter's concise `summary` (or `purpose`); the UI
shows these overall summaries, then under each chapter a read-only per-page plan
(page number, title, core message, the content bullets for that page, and the
visual form), one overall changes/additions box, one shared file
upload area, and expanded design settings. Every slide therefore needs `title`,
`core_message`, a concrete `content` list (what goes on that page, not a topic
label) and `visual`; a thin outline is not acceptable. Page edits are typed in the
overall box with the page number. It does not show per-slide editors or
open separate materials, outline or design pages. The per-page plan is
shown for review only, never as a questionnaire. Keep original facts and
unresolved assumptions explicit. Legacy materials/review modes below are only
for an explicitly requested separate workflow.

One final submission atomically records design, `content_review_edits.overall`,
`content_materials` and validated `content_material_files` in `result.json`.
Uploaded originals stay in `sources/intake/` with provenance and unread status.
No preceding material response is required. A changed audience, purpose, design
or page count is a revision request, not an error requiring another approval.
Stale outline tokens, incomplete outlines and unknown uploads still block save.
Before writing spec/§IX or generating, the agent MUST read the selected uploaded
files, apply the overall requests and selected conditions, reconcile the outline,
and record source coverage. `content_reconciliation_required: true` is that
handoff, not evidence the files have already been understood. Ask only if new
input creates a consequential unresolved conflict; do not reopen routine gates.

After 3 minutes with NO input, submit the current recommendations once and close
only after successful saving. Any note, upload or design change cancels the timer;
the user then submits manually. Uploading disables submit. Failed save keeps the
page open with the error and permits retry. Manual submit follows the same close
path. Browsers usually refuse `window.close()` for a tab the script did not open,
so a timed-out submit covers the page with its own notice instead of the plain
"확정됨": "결정이 없어서 목차대로 진행 중입니다" (outline view) or "입력이 없어서
기존 정보로 진행 중입니다" (materials view). The completed deck's preview remains
a later production output.

## Work mode decision (2026-10-25)

The same card also asks `data_mode` (2026-12-20): `actual` (default) or
`synthetic`. `synthetic` selects the synthetic-case workflow
(`workflows/synthetic-case.md`); the value is a Stage-1 anchor, is validated on
confirm and defaults to `actual` for old clients.

The same pre-authoring page shows three mutually exclusive `work_mode` options,
separate from `generation_mode` (continuous/split), visual style, and model effort.
Set `recommend.work_mode` to the user's previously stated preference; otherwise
use `standard`. Final and stage-1 submissions persist it in `result.json`; reload
and later stages restore it. Unknown IDs are rejected. Selecting a mode cancels
the no-input countdown, just like any other change. No extra confirmation window.

| ID | Label | Required execution behavior |
|---|---|---|
| `fast_track` | 패스트 트랙 모드 | Prioritize supplied sources and the confirmed existing design. Reduce optional research and alternative exploration. Do not skip mandatory source/current-fact checks, numerical validation, sequential authoring or final PPT QA. Report consequential missing facts instead of inventing them. |
| `standard` | 일반 모드 | Default. Analyze supplied sources, fill essential evidence gaps with focused checks, and perform normal authoring and validation. |
| `additional_research` | 추가 조사 모드 | Before authoring, investigate relevant current official sources, cases and alternatives. Record source URLs, dates, scope and limitations; reconcile the outline after research, then generate and validate. This adds time depending on scope, not a guaranteed multiplier. |

The agent must read the submitted work mode before research expansion or slide
authoring and record it with the reconciled plan. Optional broad research waits
until selection; preliminary source reading and necessary accuracy checks do not.
These choices NEVER change the user's model, effort or speed setting and do not
invoke a separate plugin's fast-track approval bypass. All owner-required gates
and source, financial/emissions value and final export checks remain mandatory.
Never claim a web page itself performs research: it stores the execution choice
for the agent. No guarantee of elapsed time or identical rework across modes.

`additional_research` is checked, not only stored. `research_delta.py` makes the
result of the research visible and blocks a deck in which nothing changed:

1. Before researching: `research_delta.py start <project>` saves the pages as
   they are (`analysis/research_before.json`) and lists what to look for
   (`analysis/research_needs.json`: a governing without evidence, a page with no
   figure, thin boxes, a page with no public source).
2. Research, put the findings on the pages, and record each one in
   `analysis/research_delta.json`: `scope`, `searched_on`, `limits` and
   `additions[{page, kind, text, quote, source, url, published}]`. `quote` is
   the wording as it stands on the page; `source` is the name used in that
   page's source line.
3. `research_delta.py check <project>` fails (R01–R06) when there is no record,
   a source lacks its name, URL or date, a quote is not on its page or was
   there before, the source is missing from the page's source line, or there
   are fewer than `max(3, pages / 3)` additions from two source sites.
   `diagram_deck.py` runs the same check when `deck.json` or `result.json`
   carries `work_mode: "additional_research"` and does not export while it
   fails.
4. `research_delta.py report <project>` writes `analysis/research_compare.html`:
   per changed page the governing before and after, both pages side by side,
   the new sentences and their sources. Show this page to the user with the deck.

## Optional File-first Input and Complete Review (v29)

Use the user's sequence: report/business question in chat → proposed TOC →
optional files or one short note → agent interpretation → complete slide overview →
the existing final confirmation. `content_intake.phase` selects `materials` or
`review`; omit top-level `stage` for this content flow. Existing payloads without
these phases retain the original design-confirmation behavior.

| Phase | Surface and result |
|---|---|
| `materials` | One shared drop zone plus one optional short note; proposed chapters alongside; chapter-specific input collapsed by default; no yes/no questionnaire or design choices |
| Material submit | Writes `intake_responses/IN-*.json` and `intake_latest.json`; status `materials_submitted_not_approved`, generation false |
| Agent interpretation | Read the submitted chapter notes and selected files; normal converters and actual source checks still apply; no automatic content understanding in the page |
| `review` | Every planned slide's chapter, title, visual and source/status, plus live edit fields for title, core message, content and "add to this slide" (optional `suggested_additions` chips) and one whole-outline box; existing design settings collapse by default |
| Live edits | `POST /api/intake/review_edits` autosaves `confirm_ui/review_edits.json` (`slide_review_edits.v1`, draft, generation false) for the shown revision; reloads restore it; final submit carries `content_review_edits` into `result.json` — apply it before writing §IX |
| Final submit | Button states “Create PPT from this outline” in the user's language; server binds approval to the current overview revision and consumed material response |

The user does not choose extra-information yes/no. An empty form's explicit
"Outline with existing information" action sends legacy `additional_information:
no`; any non-empty note/attachment sends `yes`. Only non-empty chapter entries
are submitted. A file alone or a short note alone is sufficient. Individual
chapter input is optional, not a checklist to complete. Missing project facts
remain pending; collect only a consequential unresolved fact after reading files.
Material submit leads to a proposed overview, not an approved PPT.
A file is stored locally under the current project's
`sources/intake/UP-<uuid>.<ext>`, retains its original filename in metadata, and
starts `unread`. A common file is attached once. Removing a file from the form
removes its use association, not the saved original. Uploads are capped at 100MB
per file, extension-limited and prevented from writing outside the project.

Browse and drag/drop use the same native file upload API for shared and chapter
areas. Queue multiple files sequentially, keep successes if another file fails,
show failed names/reasons, and disable submission until queued uploads finish.
Reloading a saved submission keeps it locked and resumes overview polling.
Language changes preserve typed notes, file associations and submission state.
The scoped INNerGEN education theme uses navy `#0B1739`, blue `#2F62F0`, pale
panels `#EEF2FF`, and white, with Pretendard / Malgun Gothic UI fonts. This UI
theme never changes the confirmed deck's design family, font or color selection.

### Materials payload

```json
{
  "content_intake": {
    "phase": "materials",
    "revision": "agent-proposal-1",
    "title": "권장 목차와 추가 자료",
    "chapters": [
      {"id": "ch01", "title": "추진 현황", "purpose": "계획 대비 현재 상태",
       "requests": ["기준일·확인된 진행 상태", "관련 계획·산출물·검토 파일"]}
    ]
  }
}
```

IDs use ASCII letters/numbers/underscore/hyphen and are unique; `shared` is
reserved for cross-chapter materials. Keep IDs stable when revising the same
chapter. The server adds `view_revision` plus any saved response/pending uploads.
The client sends this revision to `POST /api/intake/upload` (multipart:
`revision`, `chapter_id`, `file`) and `POST /api/intake/materials` (JSON:
`revision`, `additional_information: yes/no`, `entries[]` with chapter ID, text and
attachment IDs). Stale proposals, unknown chapter/file IDs and incompatible
no-extra-input submissions are rejected. Inputs lock after submission while the
agent builds the overview. Reopen materials with a new proposal revision when
the user requests revisions; preserve old snapshots.

### Complete-review payload

```json
{
  "content_intake": {
    "phase": "review",
    "revision": "agent-overview-2",
    "materials_response_id": "IN-latest-response-id",
    "chapters": [{"id": "ch01", "title": "추진 현황"}],
    "slides": [
      {"page": 1, "chapter_id": "ch01", "title": "추진 현황",
       "core_message": "확인된 상태와 미확인 항목을 구분합니다.",
       "content": ["기준일", "계획 대비 현황", "남은 검토 항목"],
       "visual": "진행·이슈·조치 표", "source_summary": "사용자 자료와 원문 위치 / 잠정",
       "suggested_additions": ["최근 3년 추이 표", "다음 회의 결정 안건"]}
    ],
    "blocking_gaps": [],
    "limitations": ["가정·잠정 결과는 장표에 표시합니다."],
    "anchor_values": {"audience": "고객 실무진"}
  }
}
```

Write the full page roster, not examples or the first few slides. Every chapter
needs a slide or a reason in `omitted_chapters`; display omission reasons. Read
the latest material response before writing `materials_response_id`. Include the
exact audience/mode/delivery/template values used to outline in `anchor_values`
when a change would alter the story. Keep actual source pointers and numerical
metadata in the normal brief/outline artifacts; source_summary is a user-readable
digest, not source validation.

`POST /api/confirm` rejects material-phase requests. Review requests require
`content_outline_approved: true` and `content_review_token` matching the served
`view_revision`, a complete ordered roster, no declared blocking gaps and the
latest consumed material response. Changed page count or pinned story anchors
require a revised overview. Confirming or submitting on an old view never approves
the new one. The API records approval; it does not generate slides.

### Agent continuation and fallback

```bash
python3 scripts/confirm_ui/server.py <project> --daemon --wait-intake --wait-timeout 50
python3 scripts/confirm_ui/server.py <project> --wait-only --wait-intake --wait-timeout 50
# After reading the response, write recommendations with the complete review.
python3 scripts/confirm_ui/server.py <project> --wait-only --wait-timeout 50
```

Keep re-running the short `--wait-only` while the server is alive; a timeout alone
means the user is still reading or editing, not that the page failed. Uploaded
files reach the agent through this wait (`intake_latest.json` → `sources/intake/`),
so the user never has to paste them into chat.

After a successful manual or timed material submission, the page requests server
shutdown and closes its browser window. The agent consumes the saved response,
authors the complete overview, and launches the review page as a new window.
Successful manual or timed review confirmation likewise closes the window.
When the user requests a separate outline and design-selection sequence, set
`content_intake.next_step: "design"` on the review payload. The review hides
design fields and labels its action as outline confirmation followed by design
selection. The agent must preserve that outline response, apply its edits, then
launch a separate design-selection payload without `content_intake` and wait for
its confirmation before authoring. The outline response alone does not authorize
generation in this explicitly separated flow.
Submission errors keep the page open. Browser restrictions may require the host
to close the submitted tab. `content_intake.auto_advance: false` disables the
timer for an explicitly manual collection; omit it for the normal three-minute
flow. Do not leave a submitted material page polling with disabled inputs.

`--wait-intake` returns only for the matching chapter input and never interprets
it as generation approval. Set `previous_response_id` when collecting another
round of inputs. The page polls for an agent-authored review and updates within
the same window. Keep host waits bounded and communicate progress. Final result
waits disregard outdated overview approvals. Use the normal chat fallback if the
local server cannot open: chapter table + attachments + full slide overview + one
final confirmation. Native fill retains its chat/fill-plan gate.

## `confirm_ui/server.py`

```bash
python3 scripts/confirm_ui/server.py <project_path> --daemon --wait   # launch + wait (single-pass default: returns on the final result)
python3 scripts/confirm_ui/server.py <project_path> --wait-only --wait-stage stage2  # staged flow only: wait for the design-system handoff
python3 scripts/confirm_ui/server.py <project_path> --wait-only       # staged flow only: wait for the final result
python3 scripts/confirm_ui/server.py <project_path> --daemon
python3 scripts/confirm_ui/server.py <project_path> --daemon --port 5051
python3 scripts/confirm_ui/server.py <project_path> --no-browser
python3 scripts/confirm_ui/server.py <project_path> --timeout 0   # disable idle auto-shutdown
python3 scripts/confirm_ui/server.py <project_path> --shutdown    # Step 4 cleanup (idempotent)
python3 scripts/confirm_ui/server.py <project_path> --daemon --wait --reopen  # show a confirmed deck's page again (user asked)
```

- **Once per deck (2026-12-08).** When `confirm_ui/result.json` already holds `status: "confirmed"` (final stage), `--daemon` and `--wait-only` (server not running) do not open the page: they log `already confirmed …`, print `{"status": "confirmed", "reused": true, "result": …}` and exit 0. Revisions read that result and never rewrite `recommendations.json`. `--reopen` bypasses this only for an explicit user request or a folder reused for a different deck. Intermediate `stage1/stage2-confirmed` results do not count.

- Binds `127.0.0.1:5050` by default — or the next free port if another project already holds it (the launch log prints the actual URL) — and auto-opens the browser (suppress with `--no-browser`). `--port <other>` forces a specific port.
- In `--daemon` mode the launcher starts the child server with browser opening suppressed, waits for `GET /api/health` to prove the server is accepting requests, then opens the printed `http://127.0.0.1:<port>` URL. If health never becomes reachable, the command fails before presenting a dead page.
- **Shares port 5050 with the live preview server** (`svg_editor/server.py`). The two never run at once: confirm is Step 4, live preview is Step 6, and Step 4 always shuts this server down on exit (see `--shutdown`) so the port is free. One port = one forward rule for the whole pipeline. They still keep **separate processes and locks** (`.confirm_ui.lock` vs `.live_preview.lock`).
- `--daemon` starts the Flask process in the background; add `--wait` in the main pipeline so the parent command returns only after the page writes a fresh `result.json`. The `--wait` budget defaults to **590 s** (`--wait-timeout`), kept under the typical 600 s tool ceiling — run the launch with a long tool timeout (≈600000 ms). On timeout the parent returns non-zero but the detached server keeps running, so the caller must re-check `result.json` once before the chat fallback (a slow user may confirm just after the wait returns).
- `--wait-only` attaches to the page already running from the first `--daemon --wait` and blocks until the page writes the requested stage. If the recorded server died (common on Windows hosts that clean up background children), it automatically restarts the confirm server on the recorded/default port so the browser's polling reconnects without user action. Use `--wait-stage stage2` for the middle design-system handoff, then the default `--wait-stage final` for the final Stage-3 confirmation. It keys on the **stage alone** (no mtime gate), because a user may submit before this wait command is issued. Same `--wait-timeout` budget; on timeout / recovery failure it returns non-zero and the caller re-checks `result.json` once before the chat fallback.
- `--shutdown` stops a confirm server left running for this project and exits — **idempotent** (a no-op when nothing is running). Tries a graceful `/api/shutdown`, falls back to killing the recorded pid, then clears the lock. SKILL.md Step 4 runs this on every path (page-confirm or chat-fallback) so the page never lingers on the shared port before live preview starts.
- Refuses to start unless `<project_path>/confirm_ui/recommendations.json` exists (except `--shutdown`, which needs no recommendations).
- Per-project lock at `<project_path>/.confirm_ui.lock` — duplicate launches are refused; stale locks (dead pid) are overwritten.
- Idle auto-shutdown after 900 s by default; `/api/shutdown` exits gracefully and releases the lock. An open page posts `/api/heartbeat` every 30 s, so the idle timer only runs out after the page is closed — a user reading the outline for a long time can still press the button.
- **Auto-proceed (3 + 3 minutes)**: each decision view counts down 3 minutes in the action bar. The `materials` view then submits "no additional material" (`POST /api/intake/materials`, the same request as its button); the final view (single-pass, staged Stage 3, or content-intake `review`) submits the shown values with `confirm_trigger: "auto_timeout"` (a click records `"button"`). Any input — an input/change event, a new attachment, or a state difference from the first snapshot — or the "Stop auto-create" button stops it for that view; a language switch keeps the same countdown. It never runs in Stage 1/2, during uploads, on an `approval_error`, or on an already-confirmed reopen. A network failure on submit is retried four times before the page tells the user to type "confirm" in chat.
- **Window close fallback**: browsers ignore `window.close()` for a tab the script did not open, so when the tab is still open 1.2 s after a submission the page hides every input (`body.is-submitted`) and shows only the submitted notice.
- **Unconfirmable outlines**: an `approval_error` disables both the button and the countdown, so `--daemon` / foreground launch refuses a review payload that has one and logs the error for the agent to fix. If the agent writes such a payload while the page is open, the action bar shows the error and the page polls every 3 s, re-rendering (and re-arming the countdown) once a corrected outline is written. The server repairs only harmless slips before validating: a slide's `chapter` key becomes `chapter_id`, and a missing or numeric-string `page` becomes its 1-based position; a wrong explicit page still fails.
- **Chat start**: "이대로 시작해줘" / "start as is" in chat is the same final confirmation — the agent writes `result.json` (`confirm_trigger: "chat"`) from the recommended values plus any autosaved `review_edits.json`, then runs `--shutdown`. Owner rule: SKILL.md Step 4.
- `/api/recommendations` derives `_template_adherence_enabled` from `<project>/templates/design_spec.md` frontmatter. Only `kind: deck` / `kind: layout` enables the Stage-1 field; no template and `kind: brand` force it off even if a stale recommendation contains the key. When enabled but no recommendation was authored, the server supplies `adaptive` as the default recommendation.
- `/api/recommendations` also injects `_template_field`: `{"mode": "selector"}` when no template is installed (the Stage-1 card is an active decks-only selector; picking a deck reveals the `template_adherence` subfield client-side, default `adaptive`), or `{"mode": "locked", "kind", "name"}` when `<project>/templates/design_spec.md` exists (the card renders as a read-only badge of the installed template; `name` is the spec's first H1). `result.json.template` folds back into `recommend.template` on later stages like the other anchors.
- `/api/template_preview/<deck_id>?lang=<zh|en|ja|ko>` serves the deck's first roster shell SVG with `{{TOKEN}}` slots substituted by fixed role sample copy (same principle as the visual-style previews — users compare visual treatment, not project content). `deck_id` is validated against `decks_index.json`; unknown ids 404; the response is `no-store`. Unresolvable external references degrade gracefully (that element simply does not render).

Dependency:

```bash
pip install flask
```

## Two kinds of field

- **Enumerable + custom** — canvas / mode / visual_style / icons. The page lists common options from `static/catalogs.json`, badges the AI's recommendation, and still offers a Custom box for edge cases (custom canvas size, bespoke narrative mode, self-provided icon system, etc.). `visual_style` additionally honors an optional `visual_style_spectrum` that badges a 3-pick personality spectrum (safe / shifted / bold, each with a temperament tag + analogy) in place of the single recommendation — see the schema below.
- **Visual examples for hard-to-name choices** — the full-screen confirmation page loads real SVG page samples from `static/style_previews/` for `visual_style`, and renders real sample SVGs from `templates/icons` for `icons`. These thumbnails make style and icon-library choices visually comparable before the user locks them. Preview copy is fixed role text (big title / section title / body / points), not project content from `recommendations.json`, so users compare visual treatment rather than copywriting. These previews are a confirmation aid only: they do not add fields to `recommendations.json` or `result.json`, and they do not replace the later Step 6 live preview.
- **Image usage multi-select** — image sources are selected as one or more catalog ids: `ai` = AI-generated, `web` = Web-sourced, `provided` = User-provided, `placeholder` = Placeholder, `none` = No images. `none` is exclusive. Recommendation and result values may be a legacy single string, but new files should use an array. When several sources are recommended, write the source ids to `recommend.image_usage` and write the actual usage strategy to `image_notes`, not a custom prose value.
- **Closed enumerable** — the Stage-1 template card (decks-only; free design default — rendered as preview cards, locked informational when Step 3 already installed a template), template adherence (conditional), formula policy / generation mode / refine spec, plus AI source only when image usage includes `ai`. These have no Custom box; out-of-catalog values snap back to the recommended option. Use pipeline vocabulary: icon ids are actual library ids such as `tabler-outline`, or `emoji` for system emoji.
- **Generative (open)** — color, typography, generated-image style. No finite catalog; the AI authors **≥3 candidates** the page renders as cards (never a single option — creative fields must offer real choice; fewer than 3 only on the honest-shortfall exception). `page_count`, `audience`, and `content_divergence` are free inputs (`content_divergence` is a free-text intent shown under audience in §c, not a fixed-option field).

**Custom box** appears only on fields whose universe is genuinely open — `canvas`, `mode`, `visual_style`, and `icons`. Image usage uses a multi-select source list plus `image_notes` instead of a Custom box. Fully closed sets — `template_adherence`, `image_ai_path`, `formula_policy`, `generation_mode`, `refine_spec` — have **no** Custom box; an out-of-catalog value there is snapped back to the recommended option.

`image_ai_path` is conditional: the page shows it and writes it to `result.json` only when `image_usage` includes `ai`. Web-sourced / User-provided / Placeholder / No images paths do not carry an AI backend choice.

## Catalogs — `static/catalogs.json` (the finite option universe)

The front-end loads `/api/catalogs` (served by the confirm server) and falls back to the static `/static/catalogs.json` if that route is unavailable. `/api/catalogs` returns the static file **with the `canvas` list synced live from `config.py CANVAS_FORMATS`** — the set of formats and their `dim` come from config (single source of truth, zero drift), while per-language labels / use text stay in catalogs.json (a plain fallback label is synthesized for any new id config adds). Keys: `canvas`, `modes`, `visual_styles` (grouped), `template_adherence`, `templates`, `icons`, `image_usage`, `image_ai_path`, `formula_policy`, `generation_mode`, `delivery_purpose`. Each entry is `{ "id", "label", "label_zh", "label_en", "label_ja", "label_ko", ... }`; descriptions use `desc_zh` / `desc_en` / `desc_ja` / `desc_ko`, and `visual_styles` groups use `group_zh` / `group_en` / `group_ja` / `group_ko`. The front-end falls back to legacy `label` / `desc` / `group`, so old catalogs still load, but new user-facing catalog text must cover all four languages (zh / en / ja / ko). English labels should mirror canonical reference names (`pyramid`, `swiss-minimal`, `Path A`, `mixed`, etc.); Chinese, Japanese, and Korean labels should be translated for users. Descriptions render inline after the option title, not as a separate selected-option line. `visual_styles` is `[{ "group", "group_zh", "group_en", "group_ja", "group_ko", "items": [...] }]`. For `canvas` you only need to maintain the per-language labels in catalogs.json; the format set and dimensions are authoritative in `config.py CANVAS_FORMATS`. `templates` is synced live from `templates/decks/decks_index.json` the same way: the static catalogs.json entry holds only the `free` option with its four-language labels; deck entries (`id`, `desc` from the index summary, `canvas_format`, `page_count`, `primary_color`, plus a `defaults` block whitelisted to the Stage-1 anchor ids `mode` / `visual_style` / `delivery_purpose` / `template_adherence`) are appended at serve time, so the card can never drift from the installed deck library.

## Round-trip data contract

Round-trip and session files live under `<project_path>/confirm_ui/`.

### Single-pass default and the staged flow

**Default — single-pass**: the main pipeline writes `recommendations.json` with **no top-level `stage` key**; the page renders every section at once and one **Confirm** writes the final `result.json` (`status: "confirmed"`). Coherence comes from the client-side cascades (deck-pick re-defaults, body-size ramp cascade) plus the AI's post-confirm reconciliation (SKILL.md Step 4).

**Staged flow (explicit user request only)**: the page runs as a **three-stage wizard in one browser session**. `recommendations.json` carries a top-level `"stage"` selector. Legacy payloads that still carry `"tier"` are accepted as read-only compatibility input, but new staged files must use `stage`.

| `recommendations.json stage` | Page renders | Button | On submit |
|---|---|---|---|
| `"stage1"` | direction anchors — the `template` card first (decks-only selector, or a locked badge when a template is already installed; a deck pick re-defaults the sections below) with `template_adherence` when a deck/layout template is active or a deck card is selected, then canvas, audience + `content_divergence` + `delivery_purpose` *(PPT only — omitted on non-PPT canvases, not written to the result)*, mode + visual_style | **Next** | writes `result.json` `{ stage: "stage1", status: "stage1-confirmed", <anchors> }`; the page does **not** close — it shows a "deriving…" state and polls `GET /api/recommendations` |
| `"stage2"` | design system — page count, color, icons, typography, formula policy | **Next** | writes `result.json` `{ stage: "stage2", status: "stage2-confirmed", <anchors + design system> }`; the page stays open and polls for Stage 3 |
| `"stage3"` | images and execution — image usage + generated-image style, generation mode, refine spec | **Confirm** | writes `result.json` `{ stage: "final", status: "confirmed", <all fields> }`, then shuts the page down |
| *(absent)* | **single-pass (pipeline default)** — every section on one page | **Confirm** | single final write (`status: "confirmed"`) |

In the staged flow the AI launches Stage 1 (`--daemon --wait`), reads the stage-1 result, **re-derives** the design-system candidates from the user's actual anchors, overwrites `recommendations.json` with `"stage": "stage2"`, and re-attaches with `--wait-only --wait-stage stage2`. After the Stage-2 result, it **re-derives** image and execution recommendations from the confirmed anchors + design system, overwrites `recommendations.json` with `"stage": "stage3"`, and re-attaches with `--wait-only` for the final result. The page preserves earlier selections across transitions (single JS session). `GET /api/session` is the browser's waiting-state endpoint: it is derived from `recommendations.json`, `result.json`, and the active server port, then persisted to `session.json` so a recovered server can resume the same stage state. Only after `/api/session` reports that the next recommendation stage is ready does the page fetch `GET /api/recommendations`. `GET /api/recommendations` is served `no-store` so polls see overwrites; on later stages the server folds already-confirmed choices from `result.json` back into the payload so a refresh / reopen re-initializes from the user's actual choices even though those sections are no longer rendered.

**Stage progression guard.** Stages confirm strictly in order — a staged `recommendations.json` may only run **one** stage past the last confirmed result. A file that skips ahead (e.g. `"stage3"` while only stage 1 is confirmed — typically an attempt to collapse Stage 2 because an active template already fixes color / typography) is never rendered: `/api/session` keeps reporting `waiting_agent` with `stage_skip: true`, and `--wait` / `--wait-only` exit `2` with a directive log line naming the expected stage to rewrite. An active deck/layout template — `strict` adherence included — does not exempt Stage 2: the template skin becomes the recommended color / typography candidate, not a reason to skip the confirmation. Single-pass files (no `stage` — the pipeline default) are not staged and bypass the guard.

### Input — `recommendations.json` (written by Strategist before launch)

Single-pass (default) files omit `stage`; a staged file adds `"stage": "stage1"` (then `stage2` / `stage3` on the later overwrites):

```json
{
  "lang": "zh",
  "recommend": {
    "canvas": "ppt169",
    "template": "free",
    "mode": "pyramid",
    "visual_style": "swiss-minimal",
    "template_adherence": "adaptive",
    "icons": "tabler-outline",
    "image_usage": ["ai", "provided"],
    "image_ai_path": "auto",
    "formula_policy": "mixed",
    "generation_mode": "continuous",
    "delivery_purpose": "balanced"
  },
  "page_count":         { "value": "12-15" },
  "audience":           { "value": "..." },
  "content_divergence": { "value": "" },
  "image_notes":        { "value": "封面和章节页用 AI 主视觉；产品页优先用户素材，缺口页可用占位符。" },
  "color": {
    "selected": 0,
    "candidates": [
      { "name": "...", "note": "...",
        "palette": {
          "background": "#FFFFFF",
          "secondary_bg": "#F4F6F8",
          "primary": "#1A3A6B",
          "accent": "#E8A317",
          "secondary_accent": "#4A7BB5",
          "body_text": "#1D2430"
        } }
    ]
  },
  "typography": {
    "selected": 0,
    "candidates": [
      { "name": "...", "note": "...",
        "sample_heading": "主题标题示例", "sample_heading_latin": "Topic Title",
        "sample_body": "关键信息摘要", "sample_body_latin": "Key message summary",
        "heading": { "cjk": "思源黑体", "latin": "Inter", "css": "'Source Han Sans SC','Inter',sans-serif" },
        "body":    { "cjk": "思源黑体", "latin": "Inter", "css": "..." },
        "body_size": 20 }
    ]
  },
  "image_strategy": {
    "selected": 0,
    "candidates": [
      {
        "name": "方案 A",
        "rendering": "vector-illustration",
        "palette": "cool-corporate",
        "visual": "扁平矢量、实色块、少阴影",
        "color": "背景 60-70% + 主色 25-30% + 强调色少量点题",
        "mood": "稳定、可信、克制"
      }
    ]
  },
  "visual_style_spectrum": [
    { "id": "soft-rounded", "tag_zh": "稳妥专业", "tag_en": "Safe & professional", "tag_ja": "手堅くプロフェッショナル", "note_zh": "像 Notion 官网", "note_en": "like the Notion site", "note_ja": "Notion公式サイト風" },
    { "id": "editorial",    "tag_zh": "编辑质感", "tag_en": "Editorial depth",     "tag_ja": "エディトリアルな質感", "note_zh": "像经济学人专题", "note_en": "like an Economist feature", "note_ja": "The Economistの特集記事風" },
    { "id": "brutalist",    "tag_zh": "硬核宣言", "tag_en": "Bold manifesto",      "tag_ja": "大胆なマニフェスト", "note_zh": "像研究机构年度宣言", "note_en": "like a research-house manifesto", "note_ja": "研究機関の年次宣言風" }
  ],
  "refine_spec": { "value": false }
}
```

> Each `candidates` array above shows **one** entry for brevity — `color` and `typography` must each carry **≥3** in a real file (a hard-locked field — install-local font lock, template-declared skin — is an honest-shortfall case and carries the single locked plan), while `image_strategy.candidates` should carry **exactly 3 non-custom recommendation** entries when AI image generation is offered. The UI adds the fourth **Custom** card itself; `selected` indexes the recommended default among the recommendation entries.

- `recommend.*` names the recommended `id` for each enumerable field (must match a `catalogs.json` id, or be a free string for a recommended custom value). The page badges and pre-selects it. **Guarantee**: if a `recommend.*` is omitted, the page falls back to the first catalog option so every enumerable field always shows one badged recommendation — but the AI should still set them for a meaningful default. Legacy aliases are accepted for old files (`line` → `tabler-outline`, `filled` → `tabler-filled`, `monochrome` → `chunk-filled`, `search` → `web`, `default` / `builtin` / `host-native` / `manual` → `auto`), but new files should write canonical ids.
- `recommend.template` names the Stage-1 template card pick: a deck id from `decks_index.json` only when the content genuinely matches that deck, otherwise `"free"` (the honest default). Omit when a template is already installed (locked card). When the confirmed stage-1 `result.json` carries a deck id, the AI runs the SKILL.md Step 3 deferred install (same structured preflight) before re-deriving Stage 2 — the template skin then **must** be authored as the recommended, pre-selected Stage-2 color / typography candidate. **Deck-pick cascade**: selecting a deck card re-defaults the Stage-1 anchors the deck declares — its `canvas_format` plus the index `defaults` ids (`mode` / `visual_style` / `delivery_purpose` / `template_adherence`) — overwriting the current value and moving the ★ badge; fields the deck does not declare stay untouched, and switching back to "free" restores the Strategist's original recommendations. The cascade fires only on a template change — every field remains freely editable afterwards.
- `recommend.template_adherence` is conditional. Write `adaptive` or `strict` only when Step 3 loaded a `kind: deck` or `kind: layout` template. The server independently checks the copied template spec and enables the field only for those two kinds; free design and brand-only templates cannot display or return it. If the template is active but the recommendation key is missing, the server supplies `adaptive`. Both values use explicit template export and require a reference SVG for every page: `strict` keeps the selected Layout contract; `adaptive` may create a new Layout under the same Master.
- `recommend.image_usage` should be an array of source ids when more than one source applies, e.g. `["ai", "provided"]`. A single string is still accepted for backward compatibility. Do not write bare `"custom"` and do not encode a mixed-source plan as prose here; write the prose to top-level `image_notes.value`.
- `image_notes` is the initial strategy note shown under the image source chips. Use it for page-role guidance and constraints: which source applies where, what to avoid, which user assets are authoritative, how realistic / abstract the imagery should be, and what can remain as placeholders. It is intent guidance, not a separate finite option.
- When `recommend.image_usage` includes `ai`, also set `recommend.image_ai_path` to one of `auto` / `codex` / `api`; the page presents these as explicit choices.
- **Color candidates carry the user-facing core `palette`**: `background`, `secondary_bg`, `primary`, `accent`, `secondary_accent`, and `body_text`. The page renders labelled swatches and offers per-role override inputs for precise single-role edits, plus a **Custom color card with a free-text box** (parallel to the custom typography box) — the user can describe the palette in words or paste HEX values instead of filling each role; this writes `color: { "name": "custom", "custom": "<text>" }` to `result.json` for the AI to interpret. Legacy `text` is accepted as an alias for `body_text`, but new files should write `body_text`. Strategist derives secondary text, borders, state colors, and visual-style neutral tiers later when writing `design_spec.md` / `spec_lock.md`; those are not user-facing confirmation choices.
- **Candidate display text may be multilingual**: color / typography candidates can provide `name_zh` / `name_en` / `name_ja` / `name_ko` and `note_zh` / `note_en` / `note_ja` / `note_ko`; the page falls back to legacy `name` / `note`. Labels resolve in the page language first, then fall back across the others (a `ja` page: ja → en → zh → ko; a `ko` page: ko → en → zh → ja; zh/en pages keep their zh↔en fallback and try `_ja` / `_ko` last), so when `lang` is `ja` or `ko` always include the matching `_ja` / `_ko` variants — otherwise the candidate labels render in English.
- **Typography candidates split CJK and Latin** for both `heading` and `body`; `css` is the fallback preview `font-family` stack. The page previews CJK sample text with `cjk + css` and Latin sample text with `latin + css`, so the two script choices are visible independently. Each candidate should include topic-matched `sample_heading`, `sample_heading_latin`, `sample_body`, and `sample_body_latin`; do not reuse unrelated fixed examples such as a digital-transformation headline for a travel, education, product, or brand deck. Each candidate should also include `body_size` — the body baseline in **px** (the system's only unit, every canvas). The initial value comes from the candidate's `body_size`, sized for the recommended delivery purpose: `text` ~20 · `balanced` ~24 · `presentation` ~32. On submit the page writes `typography.body_size` as px directly — no pt conversion, no `body_size_pt` provenance. The page exposes `body_size` as an editable numeric field whose hint shows the recommended size — **one fixed px per delivery purpose on PPT (`text` 20 · `balanced` 24 · `presentation` 32), not a range** (non-PPT ≈2.5–3.3% of height in px). The input area labels the value as px, shows the SVG px → PPT pt relation (`1px = 0.75pt`) above the input, and displays the current approximate pt value below it for user orientation only; the output contract remains px-only. The user may still edit it; an out-of-range flag only warns if the value strays far (e.g. a unit mistake). **Canvas / delivery-purpose changes update only the hint — they never rewrite a value the user can see; editing `body_size` itself cascades the per-role sizes proportionally (next bullet).** It also offers a custom typography text box so the user is not limited to the proposed candidates.
- **Per-role size override** (parallel to color's per-role HEX override): besides `body_size`, the page exposes editable inputs for `title` / `subtitle` / `annotation`. Each role is pre-filled with a starting value — the candidate's `typography.sizes[role]` if provided, otherwise a ramp suggestion (`body × ` mid-band ratio). **Body-size cascade**: each role remembers its exact ratio-to-body (seeded from the ramp or the candidate value, and re-anchored whenever the user edits that role); editing `body_size` rescales all three roles from those ratios in one go (PPT even-px snap, 6–200 clamp), so user-edited roles keep their own proportion rather than reverting to the default ramp. `delivery_purpose` / canvas changes still update only the recommended-value hint, never the values; a re-render preserves exactly what the user sees, and every role stays freely editable after any cascade. Each role input is labelled as px and shows an approximate pt equivalent (`1px = 0.75pt`) for orientation. The final values are written to `result.json` as `typography.sizes: { "title", "subtitle", "annotation" }` in **px** — every canvas, no pt and no `sizes_pt` provenance. Seeding `sizes` in a candidate is optional — omit it and each role gets its ramp suggestion.
- **`delivery_purpose`** (enumerable, PPT only) is the primary driver of the body baseline: `text` (read-close), `balanced` (business, the default), `presentation`. It is surfaced in the **§c key-information area** (beside audience, Stage 1) as a consumption-mode choice; the Stage-2 typography section then reads the confirmed value for the recommended body px — the pick itself does not rewrite the body field (inputs are independent). `recommend.delivery_purpose` pre-selects one (default `balanced`); the user's pick writes back to `result.json.delivery_purpose` as a plain id. Strategist uses it to set the px body baseline — **one fixed px per purpose (`text` 20 · `balanced` 24 · `presentation` 32), not a range** (see [strategist.md §g](../../references/strategist.md)). Non-PPT canvases omit it.
- **Combined style preview** — a compact live "overall impression" strip sits just above the color section and is **sticky**: it pins under the topbar so it stays visible while the user scrolls through the color / icon / typography sections, keeping the picking controls and their combined effect on screen together. It applies the currently selected color palette **and** typography (heading sample in `primary` over `background`, body sample in `body_text`, an `accent` bar, a `secondary_bg` chip) and repaints on every color / HEX-override / font / `body_size` change. It does not replace the per-candidate swatches or font samples (those stay for picking); it is deliberately an abstract style chip, **not** a slide-layout preview — page layout preview remains the live-preview server's job (Step 6). No schema field; it derives entirely from the existing color + typography selections.
- **Generated image style candidates** live in `image_strategy.candidates` and are shown only when `image_usage` includes `ai`. Each candidate records `rendering`, `palette`, and short `visual` / `color` / `mood` lines from Strategist h.5. Author **exactly three non-custom recommendation candidates** here; the page displays those three, then appends one built-in **Custom** card. If extra candidates are present, the page shows only the first three non-custom entries. When `rendering` / `palette` match files under `references/ai-image-comparison/`, the left preview pane displays those reference preview images for the selected candidate; when AI image generation is not selected, that left preview is hidden. The right-side option cards stay text-first and do not duplicate the gallery. The **Custom** card lists all reference-gallery `rendering` and `palette` ids from `ai-image-comparison/*/_manifest.json`, plus `custom` as a prose-only tail choice and a free-text prompt box; that prose is written to `result.json.image_strategy.custom`. If either selected dimension is `custom`, the preview intentionally falls back to prose and shows no reference image. `palette` means color behavior only — final AI image HEX values follow the confirmed `color` choice above. The chosen value is written to `result.json.image_strategy`; it is omitted when generated images are not part of the plan.
- **`visual_style_spectrum`** (optional) lets the AI surface the deck's aesthetic as a **personality spectrum** instead of one badged style. Each entry is `{ "id", "tag_zh"/"tag_en"/"tag_ja"/"tag_ko", "note_zh"/"note_en"/"note_ja"/"note_ko" }` (include the `_ja` / `_ko` variants when `lang` is `ja` / `ko`) where `id` is a real `visual_styles` catalog id; the page badges those chips with their temperament `tag` (replacing the single ★) and appends the `note` (a real-world analogy) inline. The full grouped style list and Custom box stay visible below, and `recommend.visual_style` is still the pre-selected default (it should equal the spectrum's safe pick). Author **≥3** spanning safe / shifted / bold (mirrors h.5; honest-shortfall exception applies — fewer only when the constraints genuinely cannot yield 3). The user's pick still writes back to `result.json.visual_style` as a plain id; the spectrum is presentation-only. Omit the field to fall back to the single-recommendation badge.
- `recommend.generation_mode` and `refine_spec` mirror the two mandatory notes in SKILL.md Step 4. Confirmed `generation_mode: "split"` / `refine_spec: true` are explicit user choices, equivalent to opting in through chat.
- `content_divergence` is a **free-text** field shown right under the audience box in §c — the user states in their own words how closely to follow the source vs how freely to reshape it (e.g. "stick closely to the document" / "freely restructure and expand within the source"). It is **not** a fixed-option field; blank means a balanced default. Whatever the level, facts stay sourced — reshaping develops what is in the source, never imports facts from outside it. The Strategist consumes the prose when authoring the §IX outline and records it in `design_spec.md §I`; it is **not** written to `spec_lock.md` (the Executor never reads it). It carries no page-count coupling and no source-signal recommendation — it is purely the user's stated intent. Beautify / template-fill keep content verbatim and do not surface this field.
- `lang` is a soft default (`zh` / `en` / `ja` / `ko` — the page UI supports all four); an explicit user language choice in the page (persisted to `localStorage`) wins. With neither a stored choice nor a `lang`, this install's page defaults to Korean.

### Output — `result.json` (written on submit, read by the AI)

```json
{
  "canvas": "ppt169",
  "page_count": "12-15",
  "audience": "...",
  "content_divergence": "freely restructure and expand within the source",
  "mode": "pyramid",
  "visual_style": "swiss-minimal",
  "template": "free",
  "template_adherence": "adaptive",
  "color": { "name": "...", "palette": { "background": "#...", "secondary_bg": "#...", "primary": "#...", "accent": "#...", "secondary_accent": "#...", "body_text": "#..." } },
  "icons": "tabler-outline",
  "typography": { "name": "...", "heading": { "cjk": "...", "latin": "...", "css": "..." }, "body": { "cjk": "...", "latin": "...", "css": "..." }, "body_size": 24, "body_size_unit": "px", "sizes": { "title": 42, "subtitle": 32, "annotation": 18 } },
  "delivery_purpose": "balanced",
  "formula_policy": "mixed",
  "image_usage": ["ai", "provided"],
  "image_notes": "封面和章节页用 AI 主视觉；产品页优先用户素材，缺口页可用占位符。",
  "image_ai_path": "auto",
  "image_strategy": { "name": "方案 A", "rendering": "vector-illustration", "palette": "cool-corporate", "visual": "...", "color": "...", "mood": "..." },
  "generation_mode": "continuous",
  "refine_spec": false,
  "stage": "final",
  "status": "confirmed",
  "confirmed_at": "2026-06-15T11:44:44"
}
```

The shape above is the **final** result, carrying every field. A single-pass write (the pipeline default) has no `stage` (or `stage: "final"`) and `status: "confirmed"`. In the staged flow, the intermediate **Stage 1** write carries only the anchor fields plus `"stage": "stage1"`, `"status": "stage1-confirmed"`; the AI reads it to re-derive Stage 2 and never treats it as the final confirmation. The intermediate **Stage 2** write carries anchors + design-system fields plus `"stage": "stage2"`, `"status": "stage2-confirmed"`; the AI reads it to re-derive Stage 3 and never treats it as final. Legacy `tier1` / `tier2` results are accepted for old sessions but are no longer written.

- Any option field may instead hold a **free-text custom string** (the user picked **Custom**); `color` / `typography` custom entries set `name: "custom"`. Image usage is not a custom string in new results: it is a source-id array, with free-text strategy captured in `image_notes`.
- `template` is the Stage-1 card value: a deck id, `"free"`, or — locked card — the installed template's display name (informational; never a re-install trigger). `template_adherence` accompanies it only when a deck is active.
- `image_ai_path` and `image_strategy` are omitted from `result.json` unless `image_usage` includes `ai`. Both are honored downstream as confirmed choices — and the page is only a convenience surface over the **canonical chat channel**: the same choices made in chat are honored identically when no `result.json` exists. `image_ai_path` drives the Step 5 generation ladder (`image-generator.md` §7 — `codex` forces Path A only; `api` forces the API backend; legacy `host-native` reads as `auto` and legacy `manual` routes to the user-drop handoff); the chosen `image_strategy` candidate is locked verbatim by Strategist h.5 (no re-pick).
- After the user clicks the **final Confirm** (single-pass, or Stage 3 of the staged flow), the page saves `result.json` and shuts the server down (auto-close). In the default single-pass flow, the one `--daemon --wait` returns on the final result. In the staged flow, Stage-1 and Stage-2 **Next** keep the page open while it polls for the re-derived downstream stage: the first `--daemon --wait` returns on the stage-1 result, `--wait-only --wait-stage stage2` returns on the stage-2 result, and the final `--wait-only` returns on the final result; the AI reads each immediately — no extra chat confirmation is required. Chat confirmation remains the fallback when the page cannot be used. Either way, Step 4 ends with a `--shutdown` cleanup so a never-confirmed page cannot keep holding port 5050 ahead of the Step 6 live preview.

### INNerGEN deck card

When `template: "innergen"`, Stage 1 also saves three closed choices:
`innergen_business_type` (`cdp_disclosure`, `reduction`, `regulatory`,
`inventory`), `innergen_report_type` (`proposal`, `kickoff`, `interim`,
`final`), and `innergen_variant` (`classic_grid`, `solid_navy`, `slim_line`).
They persist through staged Stage 2 and final confirmation. The page shows
the number of directly matching reference PPTXs for the business/report pair;
zero is explicitly **구성 제안**. The three frame previews use the registered
cover SVGs. After confirmation, follow
`docs/styles/innergen/report-profiles.json` and the `innergen-style` adapter:
record all three choices in the project spec and lock, use only the chosen
frame family in `page_layouts`, and derive actual facts and figures from the
current project material.

## Scope

- Confirmation surface only — Strategist authors every recommendation; the page never generates deck content.
- Template cards may show their reusable cover shells for selection. Final slide preview belongs to the live preview server (`workflows/live-preview.md`, Step 6).


## INNerGEN / INNerCarry compact chooser (v17)

A `recommend.style_family` of `innergen_basic`, `innergen_business`, or
`innercarry` opts into the compact chooser. Existing `template: innergen` also
shows it without silently staging another template. `_build_catalogs()` loads
`docs/styles/innergen/design-standard-v17.json` as `style_standard`, so previews,
size labels and materialization share the same values. General projects keep the
existing interface. Installed templates lock profile/canvas switching.

Since 2026-12-11 the first view asks two things instead of three: business type
and "어떤 자료인가", one select whose value `report|mode` sets
`innergen_report_type` and `style_delivery_mode` together (`studio_purpose` in
`InnergenStudio.apply`; an unlisted pair shows as "직접 조합"). The result block
shows governing sentence count (`governing_mode`: one / two / multi, first),
size (`density`), content detail and font, each with a one-line effect note;
`governing_lines` is no longer asked and `governing_size`, the two original
selects and `structure_goal` sit under "더 세밀하게 고르기". A structure the
user clicked is kept when other answers change (`studio_layout_user`) until
"추천 구조로 되돌리기". Cards the family overwrites (canvas, style, colour,
type, image use, and the legacy INNerGEN template card) fold into their own
group inside the details. Payload keys are unchanged; `studio_*` keys are
stripped from the final result. `governing_max_lines` in the profile follows
the governing mode (2 / 2 / 5), and `content_detail: specific` turns on the
deck-level G07 warning in `innergen_qaqc.py`.

The first view offers three families and three recommended structures. All eight structures remain available. The
existing fields remain in expandable details and are still included in the same
confirmation bundle. No gate is removed. A profile or delivery-mode click
explicitly resets that profile's canvas, font roles and colors; other choices do
not reset detailed user overrides. Previews show illustrative content only.

Round-trip anchors: `style_family`, `style_delivery_mode`,
`innergen_business_type`, `innergen_report_type`, `layout_choice`, `media_mode`,
`design_standard_version`. Values are validated against the canonical catalog.
Named-style stage-1/2 payloads also preserve the visible `color`, `typography`,
`image_usage`, and `image_notes` snapshot. These values are restored on every
stage, including reopening stage 1. Explicit detailed overrides win; empty or
non-positive font sizes are rejected. Generic projects retain their prior flow.
The `media_mode` maps to existing `image_usage` IDs `none`, `web`, or `ai`;
searching and inserting still belong to the selected owner's acquisition stage.
The "결과물 조정" choices (`density`, `content_detail`, `font_family`,
`governing_lines`, `governing_size`, `governing_mode`) are saved in `result.json`
and restored on every stage and after a reload. `governing_mode` (`one` 한
문장 · `two` 두 문장 · `multi` 여러 문장 섞기) is preselected from
`default_by_mode` in `design-standard-v17.json` (presentation·education_lecture →
`one`, education_handout → `two`, report_reading·proposal → `multi`) until the
user picks one; a user pick survives later delivery-mode changes.
Web assets require origin, license/permission status and captions. Missing assets
remain Needs-Manual. A preview never claims to have acquired an image.

After confirmation, run `style_standard.py <project>` to create
`design_profile_v17.json` and its readable table. Preserve all confirmed overrides
when copying values into the project lock. `validate_spec.py` rejects missing or
stale materialization for projects that opted into a named family. Older
projects without `style_family` keep their prior validation contract.

Since 2026-12-20 the first view reads as three numbered steps. Each family card
shows when to use it (`FAMILY_USE`) and its colour swatches. A chip row "이
자료로 무엇을 보여주려 하나요?" (`INTENTS` in `innergen_studio.js`) sets
`structure_goal` in everyday wording and names two diagrams each goal leads to;
the same field stays in "더 세밀하게 고르기". Each structure card adds "이럴 때"
and "필요한 내용". Payload keys are unchanged.

The same view opens with a collapsed "선택 안내" panel. It reads
`docs/styles/innergen/selection-guide-v41.json` through `/api/selection-guide`
and explains every deck kind (reader, usual topics, result), the data and work
modes, the five design families and the 13 diagram forms of
`content_diagrams.py` (fitting topics, required content, when to avoid), with a
live example per form from `/api/diagram-preview/<family>/<form>`. In the
outline review each page shows three diagram candidates drawn from that page's
own title, core message and content in the selected family
(`POST /api/page-diagrams`, body `{family, title, core_message, content[]}`;
content lines read as `label: description; description`, a leading number in
the description becomes the item value). Each candidate lists what the page
still lacks for that form ("보강 필요"), and the governing verdict of
`governing_judge.py` is shown under the strip. The full form list stays in a
select below the candidates. Picks are returned as
`slide_diagram_choices` (`{"<page>": "<form id>"}`, validated on
`/api/confirm`, absent when every page stays on automatic). The agent draws
those pages with `content_diagrams.py build --forms <form id>`. The deck-wide
structure cards are folded under "덱 전체 기본 구조 (선택)" and apply only to
pages without a pick.

`diagram_masterbook.py build --family <family|all>` writes the same guidance as a per-family
master book (`projects/diagram_masterbook_<family>/exports/`) for all five families, 이너젠 블루 바
included: a cover, one example page per form and fitting relation, one page per report diagram of
`report_diagrams.py` (guide key `diagrams.report_items`), then one page per report type and per
business type listing its sections or required contents from `content-requirements-v25.json`.
The "어울리는 도식" column reads the optional `diagram` key of each section in that file
(`doc_diagram_key`); edit the key there to change a suggestion. Each of these pages also draws
three summary cards on the right (length and audience, or required counts, public sources and how
figures are filled) so the page counts as a diagram page for S05.
The governing line of a page states which content it suits (`GOVERNING`, `REPORT_GOVERNING`); a
text box right of the slide, outside the printed area, tells when to use the page, what to put in
and how to write the governing, with an example message for the page content. A re-run never
overwrites an exported book: it writes `_r2`, `_r3`, … After a build run
`innergen_qaqc.py <project> --family <family> --deck-type explainer`. Report-type pages carry
`data-s06-exempt` on the SVG root because they list section names of other deck types.

### Consulting structure choices (v19)

The named-style chooser loads `docs/styles/innergen/consulting-structures-v19.json`
through `style_standard.load_standard()`. It adds seven layouts to the existing
28 and supplies concrete content previews for fourteen. These are illustrative
HTML compositions, not reusable SVG templates or 35 implemented PPT renderers.

New named-style selections carry `structure_standard_version: "19"` and
`structure_goal: "auto"` by default. The closed goal catalog is `auto`, `education`,
`proposal`, `requirements`, `procedure`, `diagnosis`, `progress`, `quantitative`,
`overview`, plus the v24 consulting-diagram goals `problem_solving`,
`performance_drivers`, `decarbonization`, `materiality_risk`, `strategy_portfolio`,
`governance`. Under `auto`, the existing education/proposal/interim/regulatory/final
rules win; then a kickoff report resolves to `problem_solving`, and the reduction,
climate-risk/ESG-rating and climate-tech business types resolve to `decarbonization`,
`materiality_risk` and `strategy_portfolio`. `consulting_structure.effective_goal`
and `innergen_studio.js effectiveGoal` must stay identical. Keep both fields in Stage-1 anchors, final submission and refresh
restoration. `layout_choice` remains the selected preferred layout. The delivery
mode controls information completeness independently of the question/structure.

Display three recommended structures with miniature examples, then a larger
selected example and its evidence requirements. Keep other reader questions
collapsed and expose the searchable full layout list on request. Selecting a
structure/goal never resets user-edited typography, colors or image sources.
Font/geometry changes still occur only through their existing named-style controls.

After final confirmation, `style_standard.py` materializes a v19 content plan
alongside the v17 numeric profile. Existing spec validation checks its exact
selection and catalog digest; legacy projects without the new fields remain
unchanged. An offline `consulting_structure.py preview` uses the same UI code but
saves `status: simulation_selection, notApplied: true`. Never treat that download
as a final project confirmation. Image search/acquisition stays in the existing owner.

When a v19 project has `analysis/source_review_v19.json`, the existing named-style
spec check also runs the declared content-contract validator. Missing review records
are not reported as content passes. Rendering and source-meaning verification remain
with the selected execution owner.

### Structure comparison and whole-deck flow (v21)

Read `docs/styles/innergen/structure-experience-v21.md`. The v21 overlay adds concrete
illustrative bodies for the remaining layouts, including the five v20 additions;
all 40 currently registered structures now have content examples. An optional
three-up comparison uses the same renderer as the selected large preview. Preserve
expanded sections and keyboard focus across re-renders. Compact examples adapt to
screen width; they do not assert the final PPT geometry.

Derive eight suggested deck flows from the existing delivery/report choices and
v20 rules. Show opening/body/closing, required content and the nine business profiles'
evidence needs without adding another mandatory choice. Keep current user intent,
confirmed outline and page count authoritative. The four media intents show layout
schematics and acquisition inputs only; no network, generation or asset insertion
occurs in the chooser. Explicit detailed image sources override media defaults.

Keep the v19 selection schema and planning filenames. Materialized content plans
add `experience_version`, `deck_story`, `business_requirements` and `media_plan`.
The digest covers v19, v20 and v21 input catalogs. Both planning CLIs reject an
intermediate result, `simulation_selection`, or `notApplied: true` before writing.
Offline downloads omit transient `studio_*` keys. No new confirmation gate.
