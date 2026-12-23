---
template_id: innergen_final_report
deck_id: innergen_final_report
kind: deck
category: brand
summary: 이너젠 블루 바 (16:9, 720×405pt, Pretendard) — 16:9 최종보고 판형. 파란 막대 제목·글머리표 거버닝 두 줄·네이티브 표 본문, PART 목차·간지(전체 목차 + 현재 장 강조), Thank you 맺음
keywords: [이너젠, 이너젠 블루 바, 최종보고형, 최종보고, 결과보고, CDP 최종보고, 블루 바 최종보고형, '16:9', Pretendard]
primary_color: "#2F62F0"
canvas_format: ppt169s
canvas_width: 960
canvas_height: 540
canvas_viewbox: "0 0 960 540"
source_canvas_width: 960
source_canvas_height: 540
source_viewbox: "0 0 960 540"
replication_mode: standard
native_structure_mode: structured
page_count: 5
placeholders:
  01_cover: ["{{SUBTITLE}}", "{{TITLE}}", "{{DATE}}"]
  02_toc_part: ["{{PAGE_NUM}}", "{{PART_LABEL}}", "{{PART_TITLE}}", "{{PART_LEAD}}", "{{CH_1}}", "{{SEC_1_1}}", "{{CH_2}}"]
  03a_content: ["{{PAGE_TITLE}}", "{{PAGE_NUM}}", "{{KEY_MESSAGE}}", "{{KEY_MESSAGE_2}}", "{{SOURCE}}", "{{CONTENT_AREA}}"]
  03b_content_table: ["{{PAGE_TITLE}}", "{{PAGE_NUM}}", "{{KEY_MESSAGE}}", "{{KEY_MESSAGE_2}}", "{{SOURCE}}", "{{HEAD_1}}", "{{ROW_1}}"]
  04_ending: ["{{THANK_YOU}}", "{{CONTACT_INFO}}"]
---

# 이너젠 블루 바 (16:9) 템플릿 — 디자인 명세

## I. Template Overview

- 근거: 내부 최종보고 덱 2종 실측. 본문 장표는 내부 빌더가 그려 왔다.
- 캔버스 960×540px (ppt169s, 720×405pt), 글꼴 `Pretendard, "Malgun Gothic", sans-serif`.
- 용도: 컨설팅 결과를 고객 앞에서 발표하는 최종보고·결과보고(40쪽 내외). 읽기용 보고서·제안서는 이너젠 네이비 헤더(`innergen_basic`, 13:9)을 쓴다.
- 이 폴더 SVG는 `scripts/build_innergen_final_report_templates.py`로 다시 만든다. 좌표를 바꿀 때는 SVG가 아니라 그 스크립트를 고친다.
- QA: `innergen_qaqc.py <project> --family innergen_final_report` (Confirm 화면에서 이 디자인을 고르면 `design_profile_v17.json`에 같은 값이 들어가 자동 선택).

## II. Color Scheme

| 역할 | HEX |
| --- | --- |
| BLUE (제목 막대·장 이름·현재 장) | `#2F62F0` |
| MBLUE (표지 머리글·PART) | `#518FFF` |
| HEAD (표 머리 행) | `#D6E2FB` |
| LBLUE (현재 장 행) | `#EEF3FE` |
| TEXT | `#000000` |
| MUTED | `#595959` |
| GREY (출처) | `#808080` |
| BORDER | `#BFBFBF` |
| PNUM·흐린 목차 | `#A6A6A6` |
| GREEN·RED (거버닝 강조) | `#2E7D32` · `#C00000` |
| NAVY (Thank you) | `#0F243F` |

## III. Typography

| 역할 | px | pt |
| --- | --- | --- |
| 표지 제목 | 32 | 24 |
| 표지 머리글 | 16 | 12 |
| 머리 제목 ('장. 장명  -  (n) 절 : 주제', 장명 파랑) | 17 (긴 제목 14.5까지) | 12.75 |
| 거버닝 (글머리표 두 줄, 기준선 68·89) | 14 | 10.5 |
| 본문·표 | 12–14 (최소 10.5) | 9–10.5 |
| 목차 표 | 11 | 8.25 |
| 출처 (기준선 530) | 8.5 | 6.4 |
| 쪽 번호 (오른쪽 위 938,24) | 11 | 8.25 |

## IV. Signature Design Elements

- 머리: 파란 세로 막대(21,13,4×30) + '1. 장명  -  (1) 절 : 주제'. 장명 부분만 `<tspan fill="#2F62F0">`.
- 거버닝: '•' 두 줄(x50 글머리표, x66 글). 대상+판단+근거, 강조는 해당 어구만 초록·빨강·파랑 굵게.
- 본문: 38–922 × 108–512. 표는 네이티브 표(셀 안 글), 머리 행 `#D6E2FB`, 테두리 `#BFBFBF` 0.75. 출처 줄 위까지 채운다.
- 목차·간지: `02_toc_part` 한 장을 PART마다 다시 쓴다(전체 목차 + 현재 장만 파랑, 나머지 회색). 장 칸은 절 행을 세로 병합한다. 단독 장 제목 간지는 쓰지 않는다.
- 맺음: 'Thank you!'(! 만 `#518FFF` tspan 가능) + Contact Us. 연락처는 덱마다 채운다(템플릿에 사람 이름을 넣지 않는다).
- 도식 색은 이너젠 라임 포인트 팔레트(`report_diagrams` `innergen_business`)를 빌려 쓴다.

## V. Page Roster

| 파일 | 레이아웃 | 쓰임 |
| --- | --- | --- |
| `01_cover.svg` | `innergen-final-cover` / 이너젠 블루 바 표지 | 파란 막대 + 영문 머리글, 두 줄 제목, 날짜, 로고, 아이소메트릭 그림 |
| `02_toc_part.svg` | `innergen-final-toc-part` / 이너젠 블루 바 목차·간지(PART) | PART n · 장 제목 · 한 줄 설명 + 장/세부 내용/쪽 표(510×345) |
| `03a_content.svg` | `innergen-final-content` / 이너젠 블루 바 본문 | 머리·거버닝 두 줄·자유 본문·출처 |
| `03b_content_table.svg` | `innergen-final-content-table` / 이너젠 블루 바 본문 표 | 머리·거버닝 + 5열 네이티브 표(본문 영역 전체) |
| `04_ending.svg` | `innergen-final-ending` / 이너젠 블루 바 맺음 | Thank you + Contact Us + 그림 |
