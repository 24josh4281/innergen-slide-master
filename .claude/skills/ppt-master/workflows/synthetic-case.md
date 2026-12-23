---
description: Build a deck without client data — invented company and figures, marked in blue and listed in a replacement guide
---

# Synthetic Case Workflow (가상 사례 모드)

> Add-on to the selected deck route (user decision 2026-12-20). The user no
> longer puts client-specific content or sensitive data into requests. They give
> the industry, the flow of the situation and the decisions to be made; the agent
> writes a complete deck around an invented company and invented figures, and
> tells the user exactly where to put the real content.

This workflow changes what the content is made of. Route selection, design
rules, QA gates and export stay with the selected owner
([`innergen-package.md`](./innergen-package.md) or the main `SKILL.md`).

## When to Run

| Signal | Action |
|---|---|
| "데이터 없이", "가상으로 채워줘", "가상 사례로", "고객사 내용 빼고" | Enter directly |
| The request gives industry, situation and decisions but no client figures | Set `recommend.data_mode: "synthetic"` on the confirmation page; the user can switch it back |
| `result.json` has `data_mode: "synthetic"` | Enter |
| The user supplies client files and asks to use them | Stay in the normal mode (`data_mode: "actual"`) |

Never switch an existing confirmed deck between modes without the user asking.

## Input

Ask only for what is missing from this list, in one message:

1. Industry and rough size (e.g. 석유화학, 매출 3조 원대, 국내 사업장 3곳).
2. Situation flow: what happened, in what order, what the problem is.
3. Decisions: what has to be decided, by whom, between which options.

Draft first, ask later: when the three items are present, do not ask anything
before the first draft. Fill every other gap with an invented value or a stated
assumption and collect at most three follow-up questions for the hand-over (see
"Follow-up Questions").

Do not ask for figures, names or documents. If the user's message contains a
real client name or internal figure anyway, do not copy it into the deck: say so
once and continue with invented values.

## What Is Invented and What Stays Real

| Content | Rule |
|---|---|
| Company name | Invented, not matching a real company or brand; first mention on each of cover and first body page carries `(가상)`, e.g. `한빛케미칼(가상)` |
| Figures of the company (emissions, sales, capacity, cost, targets, headcount) | Invented inside a range plausible for the industry and size; sums, shares and year-on-year changes must agree across pages |
| Dates, organisation and person names, internal project names | Invented; no real person |
| Situation and decisions | The user's own input, written as given; not marked |
| Regulations, schemes, standards, public statistics, market prices | Real, from current public sources, with the source line as usual; never invented and never marked |
| Other real companies | Only as public facts with a source; never as the subject company |

This is the one exception to the "do not invent figures" rule of the intake
reference and the named-style package. It applies only to values that are
marked and registered as below.

## Marking (author time)

- Draw every invented value in the marker colour `#0000FF`: a `<tspan fill="#0000FF">`
  around the value only (number with its unit, or the name), not the whole
  sentence. In a native table, set `"color": "#0000FF"` on the cell or the run.
- Use the marker colour for nothing else. Do not place an invented value on a
  dark fill; keep it where the family's body text colour is used.
- Add `#0000FF` to the deck's `spec_lock.md` palette with the note `가상값 표시`.
- Add one line to the source area of the cover or the first body page:
  `파란 글씨는 가상값입니다.` Remove nothing else from the family's chrome.
  The source line still starts with `출처:` (QA C04), so the notice goes at its
  end. `diagram_deck.py` places it this way on the first page with a source.
- A chart drawn from invented data gets the label `가상 데이터` in the marker
  colour next to its unit line, and one register item for the data set.
- `synthetic_case.py mark <project>` does the colouring from the register: it
  wraps each registered value on its page in the marker colour (SVG text and
  native-table runs) and fails on a value it cannot find. Register first, then
  run it instead of hand-marking.
- A deck made only of diagram pages can be drawn from `<project>/deck.json`
  (`family`, `cover`, `pages` with a `form` per page) by
  `diagram_deck.py <project>`; the QA gate and export stay the owner's.
- `templates/synthetic_cases/<business_type>/` holds one worked example per
  business type of `content-requirements-v25.json` (`cdp_disclosure`,
  `regulatory`, `reduction`, `inventory`, `lca_product`, `climate_risk`,
  `esg_rating`, `climate_education`, `climate_tech`): a `deck.json` (summary,
  analysis pages, decision request) and its `synthetic_register.json` with
  three questions. Start from the nearest one — copy both files into the new
  project and rewrite them for the request; never reuse an example's company
  name or figures unchanged in a deliverable. In a bar page `unit` is printed
  right after each value, so keep it to the short suffix (`%`, `억 원`) and
  register the value with that suffix.

## Register

Write `<project>/synthetic_register.json` while authoring, one item per marked
value:

```json
{
  "company": "한빛케미칼(가상)",
  "industry": "석유화학",
  "base_color": "1F2937",
  "items": [
    {"id": "S01", "page": "01_cover", "where": "표지 제목", "kind": "company",
     "value": "한빛케미칼(가상)", "replace_with": "실제 기업명"},
    {"id": "S07", "page": 5, "where": "표 2행 '총배출량'", "kind": "figure",
     "value": "1,240천 tCO2e", "replace_with": "기준연도 Scope 1+2 총배출량",
     "linked": ["S08", "S12"]}
  ]
}
```

| Field | Meaning |
|---|---|
| `page` | SVG file stem or 1-based slide number |
| `where` | Where on the page, in words the user can find without the file |
| `kind` | `company`, `figure`, `date`, `name` or `text` |
| `value` | The marked text exactly as drawn |
| `replace_with` | What real content belongs there, specific enough to look up |
| `linked` | Items that must change together (sums, shares, the same value repeated) |
| `base_color` | The family's body text colour, restored by `finalize` |
| `real` | Optional list `[{"page", "value", "source"}]` of real public figures on the pages (regulation, statistics). They stay unmarked; quotes recorded in `analysis/research_delta.json` count the same way |

## Steps

1. Author the deck through the selected owner, registering as above, then run
   `synthetic_case.py mark <project>`.
2. Before export, from the repository root:
   `python .claude/skills/ppt-master/scripts/synthetic_case.py guide <project>`
   It fails when a registered value is not blue, when blue text is not
   registered, when no company item exists, or when a name from the local
   private-name list appears on a page. It also fails when an amount, quantity
   or share on a page (%, 톤, 원, MW, tCO2e …) is neither blue nor listed as
   real, when two `figure` items with the same `replace_with` carry different
   values, and when `linked` names an unknown id. Fix and re-run until it
   passes. It writes `exports/가상값_수정안내표.xlsx`.
3. Run the owner's QA gate and export as usual.
4. Hand over the PPTX and the guide workbook together. In the final message say
   how many invented values there are and that blue text marks them, then list
   the follow-up questions (also on the workbook's `보완 질문` sheet).

## Follow-up Questions

Questions come once, with the first draft, never before it. Add them to the
register as `questions` (`id`, `page`, `question`, `options`, `affects`);
`guide` rejects more than three.

- Write two to four `options` per question, each a complete answer the user can
  pick as is; the tool adds `기타(직접 입력)` as the last choice. In chat, show
  each question with its numbered options so a reply like `Q1 2, Q2 기타: …` is
  enough. The sheet's `답` cell offers the same choices as a dropdown and also
  accepts free text.

- Ask only what would change a page's message, structure or diagram: the reason
  behind a decision, the options that were on the table, the order of events,
  who decides. Rank by how much of the deck the answer changes and keep the top
  ones.
- Never ask for a client name, an internal figure or a document. A gap of that
  kind stays an invented value in the guide table.
- State the assumption the draft already uses in `affects` (e.g. `6쪽 대안
  비교 — 지금은 2개 대안으로 가정`), so no answer is also a valid answer.
- The user answers in chat or in the sheet's `답` column
  (`synthetic_case.py answers <project> [--workbook <edited.xlsx>]` reads it).
  Apply the answers as a new deck version through the same gate; unanswered
  questions keep the draft's assumption. Do not send a second round unless the
  user asks for one.

## After the User Edits

Fast path: the user types the real value in the guide sheet's last column,
`실제 값(여기에 입력)`, and leaves the deck alone.
`synthetic_case.py apply <pptx> --workbook <guide.xlsx> -o <new.pptx>` puts
every filled value into a copy of the deck, turns those runs to the colour of
the text around them, and reports values it could not place and `linked`
values left empty while their partner was filled. Rows left empty stay blue.
It changes text only: bar lengths, chart shapes and totals drawn from an
invented figure are not redrawn, so say so when handing over a page of that
kind. It never overwrites a file.

- `synthetic_case.py check <edited.pptx>` lists the blue text still left and
  which registered values are unchanged. Exit code 1 while any blue remains.
- `synthetic_case.py finalize <edited.pptx> -o <new.pptx>` writes a copy with
  the marker colour replaced by `base_color`. It refuses while a registered
  value is unchanged; `--keep-synthetic` is only for a deck that stays a
  labelled example. It never overwrites a file.

The user changes text in PowerPoint and keeps the blue colour while editing; the
colour is removed only by `finalize`.

## Boundaries

- Never present an invented value as a fact about a real company, in the deck or
  in chat.
- A deck that still has blue text is a draft. Do not sync it to a delivery
  folder as a final version.
- Do not put client names or client figures into the register, the guide
  workbook, file names or project folder names.
