# 이너젠 장표 QA/QC 체계 v21 — 균일성 점검

작성일 2026-10-14, 규칙표 rev.22(계열 4종·거버닝 한 줄·컴팩트 글자 하한) → rev.23(v23 구조 19종을 덱 유형별 필수·마무리 세트에 반영: 착수 = 과업 개요·간트·자료 요청, 주간·격주 = 진행현황·결정 요청, 진단 = 진단표·우선순위, 최종·브리핑 = 경영진 요약 1장). 규칙표는 [qaqc-v21.json](qaqc-v21.json), 실행 스크립트는 `.claude/skills/ppt-master/scripts/innergen_qaqc.py`.

rev.24(2026-11-22): 반복 지적 사항을 ERROR로 올렸다. `content_balance_check`를 같은 게이트에서 실행(CB02·CB03 ERROR), O04 ERROR, C10 큰 차이 ERROR, G09 단순 거버닝 신설. 배경은 [recurring-feedback-v37.md](recurring-feedback-v37.md).

rev.26(2026-12-11): 거버닝 3종(한 문장·두 문장·여러 문장). G04를 종류별 줄 수로 바꾸고 G12·G13 신설, 여러 줄 거버닝이면 거버닝 상자·밑선(C01·C03)과 본문 여백(C09·C10) 기준이 늘어난 줄만큼 내려간다. 원칙은 [content-principles-v32.md](content-principles-v32.md) §4.4.

rev.25(2026-12-07): 채팅 이력에서 2번 이상 나왔는데 검사가 없던 지적을 ERROR로 넣었다. G10 거버닝 소개·안내 문장, G11 본문이 거버닝보다 큼, S05 도식 없는 장표 비율, CB13 나란한 상자 선 어긋남. 같은 날 CB07·CB09·CB11도 ERROR. 시험 실행은 `--no-write`(보고서를 쓰지 않음).

## 1. 목적과 위치

`svg_quality_checker.py`는 SVG·PPTX 변환 계약(좌표 초과, 플레이스홀더 구조, 글자 폭 추정)을 검사한다. 이 체계는 그 위에 **이너젠 디자인 규칙의 내용·균일성 층**을 더한다. 같은 규칙으로 만든 덱이 사용자마다 달라지는 원인(거버닝 길이·문체, 제목 형식, 목차와 본문 불일치, 고정 요소 위치, 글자 크기, 출처 표기, 마무리 세트)을 자동으로 잡아낸다.

실행 시점은 두 번이다.

| 시점 | 명령 | 통과 기준 |
|---|---|---|
| Executor 마지막 품질 게이트(`svg_quality_checker.py` 0 errors 직후, Step 7 내보내기 전) | `python3 scripts/innergen_qaqc.py <project> --deck-type <유형>` | ERROR 0. WARN은 사유를 적고 넘기거나 수정 |
| 전달 직전(`verify_deck.py` PASS 뒤) | `python3 scripts/innergen_qaqc.py <project> --deck-type <유형> --strict` | WARN까지 0, 또는 남긴 WARN을 전달 메모에 기재 |

출력은 `<project>/analysis/innergen_qaqc_report.md`와 `.json`이다. 이너젠 계열(`innergen_lecture` 등)에서만 쓰며, 다른 스타일에는 적용하지 않는다.

## 2. 실행

```bash
python3 .claude/skills/ppt-master/scripts/innergen_qaqc.py projects/<project> \
  --deck-type lecture            # lecture|handout|seminar|proposal|kickoff|weekly|biweekly|monthly|diagnosis|interim|final|briefing|benchmark|insight
  [--register auto|external|internal]   # 거버닝 문체 기준. auto는 다수 문체를 기준으로 삼음
  [--family innergen_lecture]    # 생략 시 design_profile_v17.json의 family
  [--strict]                     # WARN도 실패로 처리
  [--json out.json]
```

`--deck-type`을 생략하면 `design_spec.md`의 `deck_type:` 값을 읽고, 없으면 유형 의존 검사(필수 레이아웃·마무리 세트)를 건너뛴다.

## 3. 검사 코드

수준: **ERROR**(균일성 위반, 반드시 수정) · **WARN**(규칙 이탈 가능성, 확인 후 수정 또는 사유 기록) · **INFO**(권장 사항).

계열은 `design_profile_v17.json`의 family와 제목 위치로 자동 판별한다: `innergen_lecture`(v22 컴팩트) · `innergen_lecture_v20`(거버닝 2줄 구형) · `innergen_business`(960×540) · `innercarry`(1024×768). `--family`로 강제할 수 있다.

### C. 화면 고정 요소 (v17·v22 좌표, 계열별 `families.<id>`)

| 코드 | 검사 | 수준 |
|---|---|---|
| C01 | 계열 고정 요소(`atoms`: 상단 선·왼쪽 바·거버닝 밑선·푸터 선·로고) 존재 | ERROR |
| C02 | 계열 제목 위치·크기 존재, 색·볼드 | ERROR / WARN |
| C03 | 거버닝 박스(교육 계열만), 거버닝 색·굵기 | ERROR / WARN |
| C04 | 출처 줄: 근거·표·차트 레이아웃에 존재, `출처:`로 시작, 계열 기준선·크기 | WARN |
| C05 | 페이지 번호 위치 = 계열 기준, 번호 = 실제 순번, 푸터·섹션 라벨 한 종류 | ERROR / WARN |
| C06 | 계열 `min_px` 미만 글자(컴팩트: 본문 12px·회사소개/이너캐리 10.67px, 푸터 별도) | WARN |
| C07 | `spec_lock.md`에 없는 색 사용 | WARN |
| C08 | 허용 가족(Pretendard·IBM Plex Sans KR·NanumSquare·Noto Sans·Malgun Gothic) 밖의 글꼴 | ERROR |
| C09 | 거버닝 위·아래 여백 불균형: 글자 윗선~제목 띠 아래 끝, 글자 아랫선~본문 첫 요소 거리 차이가 4px 초과. 거버닝 상자가 있는 계열(교육·제안서)은 상자 안 글자 위·아래와 상자 위(제목)·아래(본문) 간격도 각각 같아야 한다(`governing.margin_balance`: 오리지널 a·b·c·d, 교육, 사업소개, 이너캐리) | ERROR |
| C10 | 본문 여백 불균형: 본문 첫 요소~거버닝 블록 간격과 본문 마지막 요소~출처 줄 간격 차이가 6px 초과, 또는 본문 왼쪽·오른쪽 여백 차이가 2px 초과(`body_balance`). 글자 폭을 모르는 `{{토큰}}`·가운데 정렬 글자는 좌우 판단에서 뺀다. 레이더·매트릭스·히트맵처럼 축 이름 칸이 한쪽에 있는 구성은 사유를 적고 넘긴다. 아래 여백이 위보다 24px 넘게 크거나 좌우가 12px 넘게 다르면 ERROR(2026-11-22). 일부러 자유 배치한 장표는 루트 `<svg>`에 `data-balance-exempt="사유"`를 적으면 WARN으로 남는다 | WARN / ERROR |

이너젠 오리지널(2026-11-03)은 프레임마다 화면 고정 요소가 달라 세 변형으로 둔다. `--family innergen_basic`(또는 계열 미지정)이면 본문 장의 제목 기준선·크기로 변형을 고른다(`family_variants`).

| 변형 | 프레임 | 제목 | 거버닝 | 출처 | 쪽 번호 |
|---|---|---|---|---|---|
| `innergen_basic` | a 격자 · b 단색 남색 | 흰 29px, x40 기준선 41(확정 덱 45도 허용) | 검정 22px Bold, 기준선 126(118·135 허용, 위·아래 여백 동일 C09) | 13px, 624(652 허용) | 오른쪽 1005, 698 |
| `innergen_basic_slim` | c 슬림라인 | 검정 29px, 기준선 52 | 22px Bold, 129(135 허용, C09) | 13px, 624 | 가운데 520, 696 |
| `innergen_basic_proposal` | d 제안서(v35) | 검정 26.67px, x23 기준선 39 | 17.33px Bold, x64 기준선 94.7(제목 띠 66.7~본문 112 가운데, C09) | 10.67px, 653 | 가운데 520, 693 |

`alt_baselines`는 사용자가 확정한 오리지널 덱(교육 덱)의 실측 위치다. 오리지널 장 구분(`03x_chapter_*`)은 표지·목차·마무리처럼 본문 검사에서 뺀다. d 제안서 목차는 최종본을 실측한 목록형이라 목차 표 의무(O03)를 적용하지 않는다(`toc_native_table: false`). 프레임 본문 장에 그린 구조는 파일명 꼬리로 적는다(`07_04a_content_classic__s08_phase_roadmap.svg` → 레이아웃 `s08-phase-roadmap`).

표지·맺음·목차·장 구분(`exempt_layout_keywords`)은 C 검사에서 제외한다.

### G. 거버닝 (v11·v20)

| 코드 | 검사 | 수준 |
|---|---|---|
| G01 | 본문 장표에 거버닝 없음 | ERROR |
| G02 | 거버닝이 제목을 반복(유사도 0.9↑) | ERROR |
| G03 | 다른 장표와 같은 거버닝 | ERROR |
| G04 | 거버닝 종류별 줄 수 초과(2026-12-11: 한 문장 2줄 · 두 문장 2줄 · 여러 문장 5줄, `governing.modes`; 계열 `max_lines`가 더 크면 그 값)(ERROR), 한 줄이 거버닝 영역 폭 초과(WARN) | ERROR / WARN |
| G05 | 문체가 덱 기준과 다름(완결 문장체 ↔ 개조식), 명사 끝맺음 | WARN |
| G06 | 지시어 시작(이는·이를 통해·또한…), 행동 없는 구호, 질문형 | WARN |
| G07 | 수치 없음 (확인 화면에서 내용 구체성을 '구체형'으로 고른 덱은 수치 있는 거버닝이 30% 미만이면 덱 단위 WARN 1건) | INFO |
| G08 | 12자 미만(명사구) | WARN |
| G09 | 단순 거버닝(2026-11-22): 공백 제외 18자 미만이면서 수치가 없으면 WARN. 이런 장표와 명사로 끝나는 거버닝, 12자 미만 거버닝을 합쳐 거버닝 있는 본문의 30%를 넘으면 덱 단위 ERROR(`governing.simple`) | WARN / ERROR |
| G10 | 거버닝이 장표를 소개·안내함('다음은', '이 장은', '표 오른쪽에 적었습니다', '~을 살펴봅니다') 또는 '제시합니다·소개합니다·보여줍니다·짚습니다'로 끝나는 서술(2026-12-07, `governing.meta`). 결론으로: 'X는 ~입니다' · '~해야 합니다' · '~이 필요합니다' · '~했습니다' · '~하고 있습니다'. 예외는 거버닝 `<text data-governing-exempt="사유">` | ERROR |
| G12 | 거버닝 3종(2026-12-11, `governing.modes`): `data-governing-mode`와 문장 수가 다름, 4문장 초과, 여러 문장 거버닝 아래가 글 줄·표뿐(ERROR). 두 문장·여러 문장에서 10자 미만 문장, 첫 문장이 판단 문장이 아님, 이어진 두 문장이 같은 말(WARN). 확인 화면에서 고른 덱 방식(`adjustments.governing_mode`, `--governing-mode`)의 최대 문장 수 초과(ERROR), `two`인데 두 문장 쪽이 절반 미만(WARN) | ERROR / WARN |
| G13 | 판단만 있고 근거 없는 거버닝(2026-12-11, `governing.core`): 12자 이상 30자 미만인데 수치도 이유·기준 표현도 없으면 WARN, 이런 장표가 덱의 30% 넘으면 ERROR | WARN / ERROR |
| G14 | 거버닝 깊이(2026-12-11, `governing.depth`, WARN): ① 수치 없는 정도어(다양한·많은·중요한·적극적·상당히 등) ② 한 문장형 안에 판단 두 개(그리고·또한·…해야 하며) ③ 두 문장형 둘째 문장에 새 수치도 근거·함의도 없음 ④ 여러 문장형 마지막 문장에 함의·행동이 없음 |
| G15 | 요약 쪽 문장이 상세 쪽 거버닝과 이어지지 않음(2026-12-11, `governing.depth.summary_*`, WARN): 제목·판형에 '요약'이 있는 쪽의 본문 문장 과반이 어느 상세 쪽 거버닝과도 겹치지 않을 때 |
| G11 | 본문 주 글자(글자 수가 가장 많은 크기, 네이티브 표 포함)가 거버닝보다 1px 넘게 큼(2026-12-07, `governing.body_size`) | ERROR |

### T. 제목 (v4·v5·v20)

| 코드 | 검사 | 수준 |
|---|---|---|
| T01 | 번호를 뺀 제목 6–34자 | WARN |
| T02 | 제목이 문장으로 끝남(~다/~요/~함/?) | WARN |
| T03 | 장 번호가 일부 장표에만 있음 | WARN |
| T04 | 같은 제목 3장 이상 반복인데 `(n/N)` 없음 | WARN |

### O. 목차 (v5·v20)

| 코드 | 검사 | 수준 |
|---|---|---|
| O01 | 목차 항목에 대응하는 본문 제목·장 구분 없음, 목차 자체가 없음(교육·착수·최종·세미나·리포트) | WARN |
| O02 | 목차 쪽 범위가 순서·총 장수와 맞지 않음 | WARN |
| O03 | 목차 장표에 표(`data-pptx-native="table"`)가 없음 — 글상자를 행 간격으로 늘어놓은 목차 | ERROR |
| O04 | 본문 표가 표 페이로드 없이 도형·글상자·선으로 그려짐 — PPTX에서 표가 아닌 개체로 나옴 | ERROR |

목차 레이아웃은 `toc.layouts` 접두로 찾으므로 장 수 변형(`…-toc-pages-4`, `innergen-classic-toc-5` 등)도 목차로 본다. 레이아웃 표지가 없는 손그림 장표는 `data-pptx-page-role="toc"`나 파일 이름(`toc.file_keywords`: `toc`, `목차`)으로 찾는다.

O03(2026-10-22): 목차는 표 하나로 만든다. 셀은 세로 가운데 정렬(`valign: ctr`)이고 행 높이가 목차 영역을 바닥선(이너캐리 y696, 교육 y632, 사업 y500)까지 나눠 가진다. 모든 목차 템플릿(`02b_toc_pages*`, `02a/02b/02c_toc_*`, 교육 `02_toc`)이 이 표를 들고 있으므로 템플릿을 쓰거나 `toc_builder.py`로 채우면 통과한다. 내보낼 때 `--native-objects`를 붙여야 PowerPoint 표(`a:tbl`)가 된다. 수준과 사용 여부는 `toc.native_table`(`required`, `level`)에서 바꾼다. 목차 아래 빈 띠(CB02)와 카드 안 상단 쏠림(CB01)은 `content_balance_check.py`가 검사한다([구조화 장표 v18 §7](structured-slides-v18.md)).

O04(2026-10-27): 목차가 아닌 장표에서 `data-pptx-native`가 없는 그룹 중 표로 보이는 가장 안쪽 그룹을 찾는다. 그룹 id가 `table`·`tbl`이면 바로 표로 보고, 아니면 같은 폭의 가로 구분선이 `min_rows - 1`개 이상이고 글자가 `min_cols`열 × `min_rows`행 이상 정렬된 그룹을 표로 본다. 이런 표는 `<g data-pptx-native="table"><metadata data-pptx-native="table">{JSON}</metadata>…미리보기 도형…</g>`으로 감싸고 `--native-objects`로 내보내야 PowerPoint 표(`a:tbl`)가 된다. 간트 막대가 얹힌 WBS 격자나 엑셀 화면 모형처럼 일부러 도형으로 둔 경우는 그룹 id에서 `table`·`tbl`을 빼고(예: `gantt-grid`) 열·행 정렬 조건에 걸리면 `native_objects.shape_table.level`을 그 덱에서만 WARN으로 낮춰 사유를 기록한다. 2026-11-22부터 기본 수준은 ERROR다(같은 지적이 세 번 반복됨). 기준은 `native_objects.shape_table`(`enabled`, `level`, `id_regex`, `min_rows`, `min_cols`)에서 바꾼다.

### L. 여백·개체 구성 (content_balance_check, 2026-11-22)

`innergen_qaqc.py`가 `content_balance_check.py`를 같은 게이트 안에서 돌린다. 예전에는 따로 돌려 경고만 냈기 때문에 같은 지적이 되풀이됐다. 수준은 `layout_balance.levels`에서 바꾼다.

| 코드 | 검사 | 수준 |
|---|---|---|
| CB01 | 카드·상자 안 내용 묶음이 위로 쏠림(위·아래 여백 불균형). `content_balance_check.py --fix`가 가운데로 옮긴다 | WARN |
| CB02 | 목차 하단 공백: 목차 표가 바닥선까지 닿지 않고 화면 높이의 10% 넘게 빔 | ERROR |
| CB03 | 본문 하단 공백: 본문 마지막 요소에서 출처 줄(없으면 바닥선)까지 화면 높이의 6% 넘게 빔. 본문 글자·행·카드·표 높이를 키워 채운다. 맺음 메시지 띠로 채우지 않는다 | ERROR |
| CB05 | 카드 안 글이 영역의 60% 미만만 채움 | WARN |
| CB06 | 한 카드의 줄·문단이 줄마다 다른 텍스트 개체. PPT에서 줄 간격을 못 고친다. 한 `<text>` + `tspan`으로 합친다. 표 행 라벨처럼 행마다 따로 있는 글을 한 카드의 줄로 잘못 볼 수 있어 WARN이다 | WARN |
| CB07 | 폭이 남는데 줄바꿈(한 어절만 다음 줄로 넘어간 경우 포함). `--fix`가 한 줄로 합친다. 도형 안 글·표 칸은 내보내기가 고르게 다시 나눈다 | ERROR(2026-12-07) |
| CB13 | 나란한 상자(높이 80% 이상 겹침)의 윗선·아랫선이 0.6~6px 어긋남. 위아래로 같은 만큼 큰 강조 상자는 제외, 상자에 `data-balance-exempt="사유"` | ERROR(2026-12-07) |
| CB15 | 높이 80px 이상 카드에서 제목 줄과 본문 2줄 이상이 한 글 개체(도형 하나)이거나, 따로 그린 제목이 본문과 함께 가운데로 내려옴. 제목 도형(위 고정) + 본문 도형(줄간격으로 채움)으로 나눈다. `--fix`가 나누고, 가운데 정렬 요약 타일(채움 60% 이상)·KPI 숫자는 제외. 완성 PPTX는 `pptx_fill_check.py` CB15 | ERROR(2026-12-07) |
| CB16 | 완성 PPTX에서 넘침·겹침: 표 행이 글 높이만큼 늘어나 아래 개체와 겹침, 상자 글이 상자 밖으로 3pt 넘게 나감, 글 줄이 다른 글·상자와 겹침. `innergen_qaqc.py`가 `exports/` 최신 PPTX를 재고(SVG보다 오래되면 건너뜀), 내보내기·수식 삽입이 표 틀 안에서 행 높이를 자동으로 맞춘다. 직접 검사·보정은 `pptx_fill_check.py --codes CB16 [--fix 새파일]` | ERROR(2026-12-08) |
| CB17 | 완성 PPTX에서 틀(바탕 도형) 안에 수식만 있을 때 수식 위·아래 여백 차이가 2.5pt와 틀 높이 8% 중 큰 값을 넘음(수식이 틀 위에 붙고 아래만 빔). `innergen_qaqc.py`가 `exports/` 최신 PPTX로 재고, 내보내기·수식 삽입이 수식 상자를 세로 가운데로 맞춘다. 직접 보정은 `pptx_fill_check.py --codes CB17 --fix 새파일` | ERROR(2026-12-08) |

주의(2026-11-23): `content_balance_check.py --fix`는 표·도식이 촘촘한 장표에서 행마다 다른 라벨을 한 덩어리로 합치거나 차트 위로 글을 옮겨 장표를 깨뜨린 사례가 있다. 완성 덱에는 통째로 돌리지 않고, 돌렸다면 바뀐 쪽을 모두 렌더로 확인한다.

자유 배치 장표(큰 도식 하나, 화면 캡처)는 루트 `<svg>`에 `data-balance-exempt="사유"`를 적어 CB03을 뺀다. 사유 없는 제외는 하지 않는다.

### S. 구조 (v18·v20)

| 코드 | 검사 | 수준 |
|---|---|---|
| S01 | 같은 레이아웃 5장 연속(INFO), 본문의 60% 초과가 한 레이아웃(WARN) | INFO / WARN |
| S02 | 덱 유형별 마무리 세트가 마지막 3장에 없음 | WARN |
| S03 | 덱 유형별 필수 레이아웃 없음(예: lecture = 목차 + 요구사항/사례 + 자가진단/핵심 정리) | WARN |
| S04 | 결론 박스·다음 행동이 거버닝과 거의 같음 | WARN |
| S05 | 도식 없는 장표(본문 상자·도형 3개 미만, 차트·그림 없음 = 글 나열·표 하나뿐)가 본문의 50% 초과(2026-12-07, `structure.plain_pages`). 2026-12-11: 그림은 본문 영역 안에 있는 것만 센다(바닥 로고 때문에 모든 장표가 도식으로 세어져 검사가 꺼져 있었다). 네이티브 표에 `data-diagram-table="<도식 이름>"`이 있고 값이 `table`이 아니면 도식으로 센다 | 교육·제안·설명 덱 ERROR, 그 밖 WARN |

### M. 편집 가능 수식 (v30)

| 코드 | 검사 | 수준 |
|---|---|---|
| M01 | `data-pptx-equation` 원문이 지원 LaTeX 부분집합으로 해석되지 않음 | ERROR |
| M02 | 수식으로 보이는 일반 텍스트(`=`·Σ·첨자 기호 조합, 분수 명령 등). 감축사업(`business_type` = reduction*)은 ERROR, 그 밖은 WARN. 한글 단어 수식은 감축사업에서도 WARN | ERROR / WARN |
| M03 | 모니터링 인자 페이지에 수식 객체가 하나도 없음 | WARN |

수식은 `<text data-pptx-equation="LaTeX">`로 작성하면 내보내기에서 PowerPoint 수식(`a14:m`)이 된다. Word·완성 PPTX는 `office_equations.py`로 만들고 `verify`로 개수를 확인한다.

## 4. 자동 검사가 못 보는 것 — 렌더 리뷰 6항

스크립트는 SVG 좌표와 글자 폭 추정으로 판단한다. PowerPoint 렌더(`verify_deck.py`의 contact sheet 또는 PowerPoint 내보내기 PNG)를 열어 다음을 사람이 확인한다.

1. 제목·거버닝·출처·푸터가 모든 본문 장표에서 같은 자리에 있는가
2. 거버닝이 두 줄 이내이고 박스 안에서 세로 가운데인가
3. 칸 글자가 넘치거나 잘리지 않는가(표·카드·배지)
4. 강조는 장표당 한 곳인가
5. 같은 질문의 장표가 같은 구조·색·위치인가
6. 사례·예시 수치에 `예시` 표기가 있는가

## 5. 흔한 결과와 처리

| 결과 | 처리 |
|---|---|
| G09 단순 거버닝 | 주제 라벨·짧은 명사구를 `대상 + 판단 + 근거(수치·기준·기한)` 한 줄로 다시 쓴다. 본문에 없는 수치는 쓰지 않는다 |
| CB03 본문 하단 공백 | 내용을 더 넣을 수 있으면 행·카드를 추가하고, 아니면 본문 글자(13→14.67px)와 행·카드 높이를 키워 출처 줄 위까지 채운다. 맺음 띠·빈 장식으로 채우지 않는다 |
| CB02 목차 하단 공백 | `toc_builder.py`로 다시 만들거나 표 행 높이를 바닥선까지 나눈다. 몇 행만 늘리지 않고 모든 행을 같은 높이로 |
| CB06 줄마다 개별 개체 | 카드 글은 처음부터 도형 안 텍스트(`data-pptx-text-shape`) 한 개체로 그린다. 다 그린 덱에 `--fix`를 돌릴 때는 `svg_output`을 먼저 복사해 두고 바뀐 쪽을 렌더로 확인한다(아래 주의) |
| O04 표가 개체로 나옴 | 표 페이로드(`data-pptx-native="table"`)로 바꾸고 `--native-objects`로 내보낸다 |
| G04 줄 수 초과 | 근거를 빼지 말고 종류를 바꾼다: 한 문장은 2줄까지, 결론과 근거를 나누면 두 문장(2줄, 문장마다 한 줄), 본문 글을 대신하면 여러 문장(5줄, 아래는 도식). 그래도 넘으면 수식어·괄호를 빼거나 범위를 제목으로 옮긴다 |
| G12 | 적어 둔 종류와 문장 수를 맞춘다. 여러 문장 거버닝 아래가 표뿐이면 표를 도식으로 바꾸거나 거버닝을 한·두 문장으로 줄인다 |
| G13 | 수치·기준·기한이나 이유(…해서, …에 따라)를 넣는다. 원칙 v32 §4.4의 확인 순서 1–5 |
| G14 | 정도어는 숫자·기준으로 바꾸고, 판단이 둘이면 두 문장으로 나누고, 둘째·마지막 문장은 이유나 독자가 할 일로 끝낸다 |
| G15 | 요약 문장과 상세 쪽 거버닝을 같은 판단·같은 낱말로 맞춘다 |
| G05 문체 혼재 | 외부 덱은 전부 `~합니다`, 내부 진행 덱은 전부 개조식. 약속 문장만 `~할 예정입니다` 허용 |
| G02 제목 반복 | 거버닝을 "그래서 무엇"으로 바꾼다. 제목은 주제, 거버닝은 판단 |
| C06 글자 하한 | 컴팩트 계열은 칸 12px·배지 10.67px, v20 교육 계열은 16px/14px. 템플릿 값을 유지 |
| C05 페이지 번호 불일치 | 장표 삽입·삭제 뒤 `PAGE_NUM`을 다시 매긴다. 목차 쪽 범위(O02)도 함께 |
| S02 마무리 세트 없음 | lecture는 `s23`/`s20`/`03b(Q&A)`, final은 `s13`+`s05`, kickoff·weekly는 `s12`+결정 요청 |
| C07 spec_lock 밖 색 | 차트·캡처용 색은 `spec_lock.md ## colors`에 먼저 등록한다 |

## 6. 규칙표 수정

`qaqc-v21.json`을 고치면 스크립트는 바로 반영한다. 새 계열은 `families`에 좌표·크기를 추가한다(현재 `innergen_lecture`(v22·v20)·`innergen_business`·`innercarry`·이너젠 오리지널 3변형 정의, 변형 묶음은 `family_variants`). 덱 유형별 마무리 세트·필수 레이아웃은 `structure.closing_layouts`·`required_layouts`에 `data-pptx-layout` 값으로 적는다. 거버닝 문체 어미·금지 구호·제목 번호 정규식도 같은 파일에 있다.

## 7. 적용 범위와 선후 관계

- v17 수치·v18 구조·v20 문법을 바꾸지 않는다. 그 규칙을 **검사**로 옮긴 것이다.
- `svg_quality_checker.py` 0 errors가 먼저다. 이 검사는 그 다음이며, `verify_deck.py`를 대신하지 않는다.
- 이 검사는 장표 한 장씩의 문법을 본다. 덱 전체의 논리(고스트 덱·목차 정합·거버닝 수치 근거·도식 관계·엔딩의 답과 다음 행동)는 v32 `innergen_story_check.py`([content-principles-v32.md](content-principles-v32.md))가, 의미 판단은 독립 AI 검토([content-review-v32.md](content-review-v32.md))가 맡는다. 순서: 이 검사 → story check → AI 검토.
- 확정된 프로젝트 잠금값(`spec_lock.md`)이 규칙표와 다르면 잠금값이 우선이고, 다른 이유를 전달 메모에 적는다.
- 2026-10-14 견본 결과: 구조화 장표 견본(23장, final, v20 계열) ERROR 0 · 교육형 견본(15장, lecture) v20 계열 ERROR 0 · 회사소개 계열 15장 ERROR 0 · 이너캐리 계열 15장 ERROR 0.
