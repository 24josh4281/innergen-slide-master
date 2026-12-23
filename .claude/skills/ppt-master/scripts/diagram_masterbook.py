#!/usr/bin/env python3
"""
PPT Master - Diagram Master Book

Builds one reference deck per INNerGEN design family (the master template of the family):
every content diagram form (content_diagrams.py FORMS) once for each relation it fits, the
report diagrams of report_diagrams.py, then one page per report type and per business type
with its required sections and contents (content-requirements-v25.json). The governing line
states which content the page suits; a text box right of the slide (outside the printed area)
tells when to use the page, what to put in and how to write the governing. The pages are the
same editable family slides a deck gets, so a page can be copied into a deck and refilled.

Usage:
    python3 scripts/diagram_masterbook.py list
    python3 scripts/diagram_masterbook.py build --family <family|all> [-o <projects dir>] [--no-export]

Examples:
    python3 scripts/diagram_masterbook.py build --family innergen_basic
    python3 scripts/diagram_masterbook.py build --family all

Dependencies:
    python-pptx (off-slide notes); content_diagrams.py, report_diagrams.py and svg_to_pptx.py of this repository
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
import xml.etree.ElementTree as ET
import sys
from xml.sax.saxutils import escape
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parents[3]
sys.path.insert(0, str(SCRIPTS))

import content_diagrams as cd  # noqa: E402
import report_diagrams as rd  # noqa: E402
from report_diagrams import SVG_NS, _copy_chrome_images, _flatten_structure, content_template, find_template  # noqa: E402

GUIDE_PATH = REPO / "docs" / "styles" / "innergen" / "selection-guide-v41.json"
# Master book page order: the question a reader asks first.
RELATION_ORDER = ("sequence", "parallel", "hierarchy", "comparison", "matrix", "quantity", "cause")
# One message per example page: subject + judgement + evidence from the example content
# (the usage guidance sits in the source line). Unique per page; one line at 16pt.
# Governing of a master book page: which content the diagram suits and why (subject + judgement
# + evidence about the diagram). The example message for the page content goes to the off-slide note.
GOVERNING = {
    ("sequence", "chevron"): "순서가 분명한 3~6단계 절차에는 가로 화살표 단계가 가장 알맞은 도식입니다",
    ("sequence", "steps"): "단계별 설명이 2줄을 넘으면 세로 번호 단계로 내려 써야 합니다",
    ("sequence", "timeline"): "항목 절반 이상에 시점이 있으면 시간축에 놓아 간격을 보여야 합니다",
    ("sequence", "table"): "단계별 기간과 할 일을 줄 맞춰 견주려면 표로 정리해야 합니다",
    ("parallel", "cards"): "대등한 2~6개 항목에는 같은 크기의 번호 카드가 알맞은 도식입니다",
    ("parallel", "table"): "대등한 항목을 같은 틀로 견주려면 9개 이하의 표가 필요합니다",
    ("parallel", "hub"): "한 목표를 이루는 3~6개 요소는 중심과 구성 요소로 묶어야 합니다",
    ("hierarchy", "table"): "상위 과업과 세부 과업을 빠짐없이 적으려면 묶음 표가 필요합니다",
    ("hierarchy", "tree"): "묶음이 2개 이상이고 항목이 10개 이하이면 트리가 알맞은 도식입니다",
    ("hierarchy", "layers"): "아래가 위를 받치는 2~4개 층은 층 구조로 쌓아 보여야 합니다",
    ("comparison", "cards"): "영역마다 현행과 목표를 따로 읽게 하려면 카드로 나누어야 합니다",
    ("comparison", "table"): "여러 영역의 두 값을 한 줄씩 견주려면 비교 표가 필요합니다",
    ("comparison", "two_column"): "현재와 목표의 차이에는 6개 항목 이하의 2열 대비가 가장 분명한 도식입니다",
    ("matrix", "table"): "두 기준의 점수를 숫자로 확인하려면 표로 먼저 정리해야 합니다",
    ("matrix", "matrix"): "두 기준으로 10개 이하 과제의 우선순위를 가리려면 2×2 매트릭스가 필요합니다",
    ("matrix", "bars"): "한 기준의 크기 순서만 보이려면 가로 막대로 줄 세워야 합니다",
    ("quantity", "cards"): "숫자마다 뜻을 풀어 주려면 카드에 숫자와 설명을 함께 두어야 합니다",
    ("quantity", "table"): "정확한 값을 찾아 읽게 하려면 막대보다 숫자 표가 필요합니다",
    ("quantity", "bars"): "8개 이하 항목의 크기 차이에는 가로 막대가 가장 분명한 도식입니다",
    ("quantity", "kpi"): "기억시킬 핵심 숫자가 2~4개이면 큰 숫자 카드가 알맞은 도식입니다",
    ("cause", "steps"): "원인에서 결과까지 설명이 길면 세로 번호 단계로 풀어 써야 합니다",
    ("cause", "cards"): "원인·영향·결과를 같은 무게로 보이려면 카드로 나란히 두어야 합니다",
    ("cause", "table"): "원인과 결과의 내용을 줄 맞춰 확인하려면 표로 정리해야 합니다",
    ("cause", "chain"): "원인이 결과로 이어지는 2~5개 고리에는 화살표 체인이 알맞은 도식입니다",
}
REPORT_GOVERNING = {
    "schedule": "기간이 정해진 과업은 간트로 그려 겹침과 보고 시점을 보여야 합니다",
    "procedure": "단계별 활동과 산출물이 2개 이상이면 추진절차 흐름이 필요합니다",
    "status": "3~6개 과업의 현황·계획·상태에는 진행 현황 표가 알맞은 도식입니다",
    "issues": "이슈는 영향·조치·기한을 한 줄에 놓아 책임을 분명히 해야 합니다",
    "scope_modules": "수행 범위는 2~6개 모듈과 활동으로 나누어 과업 경계를 정해야 합니다",
    "scope_matrix": "대상마다 범위가 다르면 대상표에 포함·선택·제외를 표시해야 합니다",
    "scope_deliverables": "넘겨줄 산출물은 목록으로 내용과 단계를 함께 약속해야 합니다",
}
# Which diagram suits a report section, matched on the section label (first hit wins).
SECTION_DIAGRAMS = (
    (r"표지|목차|맺음|감사|부록|Appendix|저자|첨부", "디자인 틀 쪽(도식 없음)"),
    (r"다음 단계|Q&A|요청|결정", "표 · 세로 번호 단계"),
    (r"배경|맥락|동향|제도", "가로 막대 · 큰 숫자 카드 · 시간축"),
    (r"일정|간트|로드맵", "수행일정 간트"),
    (r"진행\s?현황|현황판|이번 주 진행|수행 현황", "세부 진행 현황"),
    (r"이슈|리스크|한계", "이슈·조치 표"),
    (r"산출물|성과품", "산출물 목록"),
    (r"범위|대상", "수행범위 모듈 · 수행범위 대상표"),
    (r"접근|추진방안|절차|단계|방법", "가로 화살표 단계 · 추진절차 흐름"),
    (r"vs|비교|Gap|차이|AS-IS|히트맵", "현행 → 목표 2열 · 표"),
    (r"우선순위|종합|매핑", "2×2 매트릭스"),
    (r"체계|인력|역할|Framework", "트리 · 중심과 구성 요소"),
    (r"요약|핵심|Takeaways|정리|결론|목표|기대효과|목적|권고|Key|개요", "번호 카드"),
    (r"현황|결과|실적|수치|지표", "가로 막대 · 큰 숫자 카드"),
    (r"원인|진단|쟁점|과제", "원인 → 영향 → 결과 · 표"),
    (r"계획", "표 · 세로 번호 단계"),
    (r"사례|요구사항", "번호 카드 · 표"),
)
STAGE_SHORT = {"proposal": "제안", "kickoff": "착수", "weekly": "주간", "biweekly": "격주", "monthly": "월간",
               "diagnosis": "진단", "interim": "중간", "final": "최종", "briefing": "브리핑", "benchmark": "벤치마킹",
               "lecture": "강의", "handout": "교재", "seminar": "세미나", "insight": "인사이트", "explainer": "설명자료"}
REQUIREMENTS_PATH = GUIDE_PATH.with_name("content-requirements-v25.json")
ARCHITECTURE_PATH = GUIDE_PATH.with_name("content-architecture-v20.json")
PROFILES_PATH = GUIDE_PATH.with_name("innergen-profiles-v16.json")
GOVERNING_EXAMPLE = {
    ("sequence", "chevron"): "첫해 산정을 마감하려면 진단부터 이관까지 5단계를 10주 안에 마쳐야 합니다",
    ("sequence", "steps"): "앞 단계 산출물이 다음 단계의 입력이므로 5단계 순서를 지켜야 합니다",
    ("sequence", "timeline"): "8주차 전 대상 확산을 위해 시범 산정을 5주차까지 끝내야 합니다",
    ("sequence", "table"): "10주 일정의 지연을 막으려면 단계별 기간과 할 일의 사전 확정이 필요합니다",
    ("parallel", "cards"): "연결 공시 준비에는 경계·데이터·Scope 3·통제 4개 과제가 함께 필요합니다",
    ("parallel", "table"): "4개 과제는 할 일이 서로 달라 과제별로 나누어 추진해야 합니다",
    ("parallel", "hub"): "4개 과제 중 하나라도 빠지면 연결 공시가 어려워 함께 추진해야 합니다",
    ("hierarchy", "table"): "연결 기준 산정은 3대 과업, 7개 세부과업으로 나누어 수행해야 합니다",
    ("hierarchy", "tree"): "연결 기준 산정은 범위·산정·운영 3대 과업, 7개 세부과업의 구조입니다",
    ("hierarchy", "layers"): "산정과 운영을 쌓으려면 범위를 먼저 확정해야 합니다",
    ("comparison", "cards"): "취합·계수·승인 3개 영역 모두 현행 기준이 목표에 못 미치고 있습니다",
    ("comparison", "table"): "법인 간 수치 불일치를 줄이려면 3개 영역의 기준 통일이 필요합니다",
    ("comparison", "two_column"): "법인마다 다른 현행 기준을 하나로 맞춰 불일치를 없애야 합니다",
    ("matrix", "table"): "5개 과제는 효과와 용이성 기준으로 추진 순서를 정해야 합니다",
    ("matrix", "matrix"): "효과가 크고 쉬운 3개 과제는 금년에 먼저 추진해야 합니다",
    ("matrix", "bars"): "금년 추진 대상은 기대 효과가 큰 과제 순으로 정해야 합니다",
    ("quantity", "cards"): "Scope 2가 가장 커서 전력 계약 관리부터 손대야 합니다",
    ("quantity", "table"): "Scope 2 비중이 78%로 가장 커서 전력 사용 관리가 우선 과제입니다",
    ("quantity", "bars"): "Scope 2가 전체의 78%를 차지해 전력 계약 관리가 감축의 핵심입니다",
    ("quantity", "kpi"): "배출의 78%가 Scope 2에 몰려 있어 전력 관리가 우선 과제입니다",
    ("cause", "steps"): "취합 기준이 없어 수치가 어긋나고 검증 리스크가 커지고 있습니다",
    ("cause", "cards"): "기준 부재·수치 불일치·검증 리스크는 서로 이어진 한 문제입니다",
    ("cause", "table"): "불일치와 검증 리스크를 줄이려면 원인인 취합 기준부터 고쳐야 합니다",
    ("cause", "chain"): "취합 기준 부재가 수치 불일치로 이어져 공시 검증 리스크가 커지고 있습니다",
}
# Extra detail lines for the status example (per item: done, next).
STATUS_DETAILS = [
    (["감축 잠재량 상위 5개 설비 선정", "진단 결과서 제출"], []),
    (["적용 방법론 1건 확정", "추가성 검토 결과 공유"], ["시나리오별 배출량 비교", "산정식 검토 회의 1회"]),
    (["인자 12개 목록 작성", "측정 지점 도면 표시"], ["담당자와 측정 주기 확정", "기록 양식 배포"]),
]
# Scope variants report_diagrams.EXAMPLES does not carry (public wording only).
SCOPE_VARIANTS = {
    "scope_matrix": {
        "kind": "scope", "variant": "matrix", "stage": "kickoff", "target_label": "사업장",
        "governing": "3개 사업장은 Scope 1·2를 모두 산정하고 Scope 3는 본사만 포함할 예정입니다",
        "columns": ["Scope 1", "Scope 2", "Scope 3", "제3자 검증"], "attributes": ["형태", "위치"],
        "targets": [
            {"name": "본사", "attributes": {"형태": "사무", "위치": "서울"},
             "scope": {"Scope 1": "포함", "Scope 2": "포함", "Scope 3": "포함", "제3자 검증": "포함"}},
            {"name": "1공장", "attributes": {"형태": "생산", "위치": "울산"},
             "scope": {"Scope 1": "포함", "Scope 2": "포함", "Scope 3": "선택", "제3자 검증": "포함"}},
            {"name": "2공장", "attributes": {"형태": "생산", "위치": "여수"},
             "scope": {"Scope 1": "포함", "Scope 2": "포함", "Scope 3": "선택", "제3자 검증": "포함"}},
            {"name": "물류센터", "attributes": {"형태": "물류", "위치": "평택"},
             "scope": {"Scope 1": "포함", "Scope 2": "포함", "Scope 3": "제외", "제3자 검증": "선택"}},
            {"name": "해외 법인", "attributes": {"형태": "판매", "위치": "해외"},
             "scope": {"Scope 1": "선택", "Scope 2": "선택", "Scope 3": "제외", "제3자 검증": "제외"}}],
    },
    "scope_deliverables": {
        "kind": "scope", "variant": "deliverables", "stage": "kickoff",
        "governing": "진단·산정·운영 단계마다 산출물 1~2건씩 모두 6건을 납품할 예정입니다",
        "deliverables": [
            {"name": "경계 대조표", "phase": "진단", "illustrative": False,
             "desc": ["연결 대상 법인 목록", "배출 보고 경계와 대조", "차이 법인과 사유", "적용한 통합 기준", "확정 결과 승인 기록"]},
            {"name": "데이터 사전", "phase": "진단", "illustrative": False,
             "desc": ["활동자료 항목과 단위", "자료 출처와 담당", "취합 주기와 마감일", "증빙 보관 기준", "항목별 검토 방법"]},
            {"name": "산정 워크북", "phase": "산정", "illustrative": False,
             "desc": ["사업장별 활동자료 입력", "배출계수와 출처", "Scope 1·2 계산식", "전년 대비 증감 확인", "사업장 합계와 연결 합계"]},
            {"name": "Scope 3 산정서", "phase": "산정", "illustrative": False,
             "desc": ["범주별 해당 여부", "범주별 산정 방법", "적용 계수와 가정", "제외 범주와 사유", "다음 해 확대 계획"]},
            {"name": "운영 절차서", "phase": "운영", "illustrative": False,
             "desc": ["취합·검토·승인 순서", "단계별 담당과 기한", "수정 이력 관리 방법", "검증 대응 절차", "연간 일정표"]},
            {"name": "교육 자료", "phase": "운영", "illustrative": False,
             "desc": ["산정 원칙과 용어", "워크북 사용 방법", "자주 나는 오류 사례", "다음 해 재수행 순서", "실습용 예제 파일"]}],
    },
}

# Forms whose text sits beside a mark; they keep the short example text.
COMPACT_FORMS = ("bars", "kpi")
# Extra description lines for the thin examples of content_diagrams.EXAMPLES, so a tall
# card or table row is filled the way a real page is (public GHG Protocol wording only).
ENRICH = {
    "quantity": [
        ["지역 기반과 시장 기반 두 방식으로 나누어 산정하고 차이를 함께 표시",
         "전력구매계약과 인증서 구매는 계약 기간과 물량을 확인해 반영",
         "사업장별 전력 사용량을 월 단위로 모아 증감 원인을 점검"],
        ["15개 카테고리 가운데 관련성이 큰 항목부터 순서대로 산정",
         "협력사 실측 자료를 받기 어려우면 지출 기반 추정으로 시작",
         "산정 범위와 추정 방법을 해마다 같은 기준으로 기록"],
        ["연료 종류별 사용량과 배출계수의 출처를 함께 관리",
         "냉매 누출 같은 비연소 배출원도 빠짐없이 목록에 포함",
         "설비 교체 계획과 맞추어 연도별 감축량을 다시 계산"],
    ],
    "comparison": [
        ["제출이 늦은 법인은 전년 값을 임시로 넣어 마감 뒤에 다시 고침",
         "제출 전에 자동 점검으로 단위와 누락 항목을 먼저 걸러냄"],
        ["계수 변경이 공유되지 않아 연도 간 비교가 어려움",
         "계수를 바꿀 때는 적용 시점과 사유를 공지하고 전년 값도 함께 재계산"],
        ["검토 기록이 메일에 흩어져 담당자가 바뀌면 이력을 찾지 못함",
         "승인 기록을 한 곳에 모아 검증 기관의 질의에 같은 자료로 답변"],
    ],
    "cause": [
        ["공통 양식과 제출 일정이 없어 취합 담당자의 재확인 작업이 늘어남"],
        ["차이의 원인을 법인별로 다시 추적해야 하여 마감 일정이 밀림"],
        ["검증 대응에 인력이 묶여 다음 해 산정 준비가 늦어짐"],
    ],
}


def load_guide() -> dict:
    guide = json.loads(GUIDE_PATH.read_text(encoding="utf-8"))
    missing = sorted(set(cd.FORMS) - {d["id"] for d in guide["diagrams"]["items"]})
    if missing:
        raise SystemExit(f"[masterbook] selection-guide에 설명이 없는 도식: {', '.join(missing)}")
    kinds = {"scope" if d["id"].startswith("scope_") else d["id"] for d in guide["diagrams"]["report_items"]}
    if set(rd.KINDS) - kinds:
        raise SystemExit(f"[masterbook] selection-guide에 설명이 없는 보고서 도식: {', '.join(sorted(set(rd.KINDS) - kinds))}")
    return guide


def pages(guide: dict) -> list[dict]:
    """Return one entry per (relation, form) pair that the example content fits."""
    forms = {d["id"]: d for d in guide["diagrams"]["items"]}
    questions = {q["id"]: q for q in guide["diagrams"]["questions"]}
    out = []
    for relation in RELATION_ORDER:
        example = cd.EXAMPLES[relation]
        for form, spec in cd.FORMS.items():
            if relation in spec[0] and spec[1](example):
                out.append({"relation": relation, "form": form, "guide": forms[form], "question": questions[relation]})
    return out


def page_data(entry: dict, number: int) -> dict:
    """Example content with the master book title, guidance line and source."""
    data = copy.deepcopy(cd.EXAMPLES[entry["relation"]])
    guide, question = entry["guide"], entry["question"]
    data["relation"] = entry["relation"]
    data["page"] = number
    data["title"] = f"도식 사례 {number - 1:02d} · {guide['label']}({question['label']})"
    data["section"] = "도식 마스터북"
    data.setdefault("hub", "연결 기준 공시 준비")   # the hub centre is the subject, not the page title
    data["governing"] = GOVERNING[(entry["relation"], entry["form"])]
    data["governing2"] = f"필요한 내용: {guide['needs']}"
    data["note"] = diagram_note(guide, GOVERNING_EXAMPLE[(entry["relation"], entry["form"])],
                                f"content_diagrams.py build --forms {entry['form']}")
    extras = [] if entry["form"] in COMPACT_FORMS else ENRICH.get(entry["relation"], [])
    for item, extra in zip(data["items"], extras):
        if isinstance(item.get("desc"), list):
            item["desc"] = [*item["desc"], *extra]
        elif isinstance(item.get("a"), str):
            item["a"], item["b"] = f"{item['a']}. {extra[0]}", f"{item['b']}. {extra[1]}"
    data["source"] = f"본문은 예시입니다 · 도식 ID {entry['form']} · 쓰는 법과 넣을 내용은 슬라이드 오른쪽 밖 안내에 있습니다"
    return data


def diagram_note(guide: dict, example: str, command: str) -> list[tuple[str, str]]:
    """Off-slide note of a diagram page: when to use it, what to put in, how to write the governing."""
    return [("이럴 때 씁니다", f"{guide['one_line']} 맞는 주제: {' · '.join(guide['topics'])}"),
            ("넣을 내용", guide["needs"]),
            ("피할 때", guide["avoid"]),
            ("거버닝 쓰는 법", "결론을 한 문장으로 씁니다(대상 + 판단 + 근거). 끝은 '~입니다 · ~해야 합니다 · ~이 필요합니다 · "
             "~했습니다 · ~하고 있습니다'. 이 쪽 내용이라면: " + example),
            ("만드는 법", f"본문 글자만 바꿔 쓰거나 {command} 로 새로 그립니다")]


def suggest_diagram(label: str) -> str:
    for pattern, name in SECTION_DIAGRAMS:
        if re.search(pattern, label, re.I):
            return name
    return "표"


def draw_profile(cv, data: dict, box, fit) -> None:
    """A native table (`heads`, `rows`, column `weights`) with the `facts` cards stacked on its right."""
    X, Y, W, H = box
    facts = data.get("facts", [])
    if facts:
        gap = cv.fam["ladder"][1] * 0.6
        side = W * 0.25
        each = (H - gap * (len(facts) - 1)) / len(facts)
        cd._titled_boxes(cv, fit, "profile-fact", [
            {"x": X + W - side, "y": Y + k * (each + gap), "w": side, "h": each, "title": title,
             "text": "\n".join(lines), "bar": True} for k, (title, lines) in enumerate(facts)])
        W -= side + gap
    head_h = cv.fam["ladder"][1] * 2.4
    rows = [[cd._tc(h) for h in data["heads"]]] + [[cd._tc(c) for c in row] for row in data["rows"]]
    n = len(data["rows"])
    total = sum(data["weights"])
    cd._native_table(cv, fit, X, Y, [W * w / total for w in data["weights"]], [head_h] + [(H - head_h) / n] * n,
                     rows, key_cols=data.get("key_cols", 1), what="구성 표")


def profile_pages() -> list[dict]:
    """One page per report type and per business type, from the content rule files."""
    req = json.loads(REQUIREMENTS_PATH.read_text(encoding="utf-8"))
    arch = json.loads(ARCHITECTURE_PATH.read_text(encoding="utf-8"))["deck_types"]
    prof = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))["business_types"]
    out = []
    for k, (key, spec) in enumerate(req["report_types"].items(), 1):
        sections = spec["sections"]
        need = sum(bool(x.get("required")) for x in sections)
        low, high = spec["pages"]
        more = arch.get(key, {})
        note = [("이럴 때 씁니다", f"{spec['label_ko']} 자료의 목차를 잡을 때 표의 순서를 그대로 뼈대로 씁니다."),
                ("넣을 내용", f"필수 {need}개 구성은 빠지면 QA에서 걸립니다. 선택 구성은 내용이 있을 때만 넣습니다. 분량 {low}~{high}쪽.")]
        if more:
            note += [("읽는 사람과 질문", f"{more['audience']} — {more['reader_question']}"),
                     ("거버닝 쓰는 법", more["governing_style"]),
                     ("꼭 들어갈 것", " · ".join(more["must_have"]))]
        note.append(("도식 고르기", "'어울리는 도식'은 출발점입니다. 내용의 관계(순서·대등·비교·크기·원인)에 맞춰 앞쪽 도식 사례에서 고릅니다."))
        rows = [[str(n), x["label"], "필수" if x.get("required") else "선택", x.get("diagram") or suggest_diagram(x["label"])]
                for n, x in enumerate(sections, 1)]
        must = more.get("must_have") or [x["label"] for x in sections if x.get("required")][2:6]
        facts = [("분량·구성", [f"{low}~{high}쪽", f"필수 {need}개 · 선택 {len(sections) - need}개"]),
                 ("읽는 사람", [more.get("audience", "주제를 처음 읽는 실무자")]),
                 ("꼭 들어갈 것", must[:4])]
        out.append({"id": f"type_{key}", "kind": "report_type", "label": spec["label_ko"],
                    "title": f"보고 유형 {k:02d} · {spec['label_ko']}",
                    "governing": f"{re.sub(r'[(].*[)]', '', spec['label_ko'])} 자료에는 {low}~{high}쪽 안에 필수 {need}개 구성을 이 순서로 담아야 합니다",
                    "governing2": "필수 구성은 빠지면 QA에서 걸리므로 선택 구성만 내용에 맞춰 줄여야 합니다",
                    "heads": ["순서", "구성", "구분", "어울리는 도식"], "weights": [0.09, 0.36, 0.11, 0.44], "key_cols": 2,
                    "rows": rows, "facts": facts,
                    "source": "구성 기준: Slide Master 보고 유형별 내용 규칙 · 선택 구성은 내용이 있을 때만 넣습니다", "note": note})
    for k, (key, spec) in enumerate(req["business_types"].items(), 1):
        items = spec["items"]
        sources = prof.get(key, {}).get("sources", [])
        rows = [[x["label"], "필수" if x["level"] == "ERROR" else "권장",
                 " · ".join(STAGE_SHORT.get(v, v) for v in x["stages"]) if x.get("stages") else "모든 보고 유형"] for x in items]
        must = sum(x["level"] == "ERROR" for x in items)
        facts = [("꼭 넣을 내용", [f"필수 {must}개", f"권장 {len(items) - must}개"]),
                 ("주요 공개 출처", [", ".join(sources[:6]) or "공개 자료만 사용"]),
                 ("수치 채우는 법", ["고객 수치는 가상 값(파란 글씨)", "제도·통계는 공개 출처의 실제 값"])]
        note = [("이럴 때 씁니다", f"{spec['label_ko']} 과업의 자료를 만들 때 빠진 내용이 없는지 이 표로 확인합니다."),
                ("읽는 사람의 질문", spec["reader_question"]),
                ("넣을 내용", "'필수'는 어느 보고 유형에서든 넣고, '권장'은 오른쪽 칸의 보고 유형일 때 넣습니다."),
                ("수치와 출처", "고객 수치는 가상 사례 모드(파란 글씨)로 채우고, 제도·통계는 공개 출처의 실제 값을 씁니다."),
                ("도식 고르기", "내용마다 관계를 먼저 정하고 앞쪽 도식 사례에서 고릅니다.")]
        out.append({"id": f"business_{key}", "kind": "business_type", "label": spec["label_ko"],
                    "title": f"사업 성격 {k:02d} · {spec['label_ko']}",
                    "governing": f"{spec['label_ko']} 자료에는 독자 질문에 답할 아래 {len(items)}개 내용이 필요합니다",
                    "governing2": "'필수'는 모든 보고 유형에, '권장'은 오른쪽 칸의 보고 유형에 넣어야 합니다",
                    "heads": ["꼭 넣을 내용", "구분", "넣는 보고 유형"], "weights": [0.34, 0.1, 0.56],
                    "rows": rows, "facts": facts, "source": "내용 기준: Slide Master 사업 성격별 내용 규칙 · 출처는 공개 자료만 씁니다", "note": note})
    return out


def second_governing(svg: str, text: str) -> str:
    """이너젠 블루 바 has two governing bullets; other families have no second slot."""
    return svg.replace("{{KEY_MESSAGE_2}}", escape(text))


def add_notes(pptx_path: Path, notes: dict[int, list[tuple[str, str]]], font: str) -> None:
    """Put each page's note in a text box right of the slide (outside the printed area)."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Cm, Pt
    prs = Presentation(str(pptx_path))
    for number, slide in enumerate(prs.slides, 1):
        note = notes.get(number)
        if not note:
            continue
        lines = sum(1 + (len(text) // 26 + 1) for _head, text in note) + 2
        box = slide.shapes.add_textbox(prs.slide_width + Cm(0.6), Cm(0.4), Cm(9.0), Pt(10 * 1.35 * lines))
        box.name = "작성 안내(슬라이드 밖)"
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor(0xF2, 0xF2, 0xF2)
        box.line.color.rgb = RGBColor(0xBF, 0xBF, 0xBF)
        frame = box.text_frame
        frame.word_wrap = True
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(frame, side, Cm(0.25))
        entries = [("작성 안내 · 슬라이드 밖이라 발표·인쇄에 나오지 않습니다", None)]
        for head, text in note:
            entries += [(f"■ {head}", None), (text, False)]
        for k, (text, plain) in enumerate(entries):
            para = frame.paragraphs[0] if k == 0 else frame.add_paragraph()
            run = para.add_run()
            run.text = text
            run.font.size = Pt(10)
            run.font.name = font
            run.font.bold = plain is None
            run.font.color.rgb = RGBColor(0, 0, 0)
            if plain is None and k:
                para.space_before = Pt(5)
    prs.save(str(pptx_path))


def report_data(guide: dict, number: int) -> dict:
    """Example data of one report diagram (report_diagrams.py) with the master book frame."""
    kind = guide["id"]
    data = copy.deepcopy(SCOPE_VARIANTS[kind] if kind in SCOPE_VARIANTS
                         else rd.EXAMPLES["scope" if kind == "scope_modules" else kind])
    if kind == "status":  # fuller rows, the way a real progress page reads
        for item, (done, nxt) in zip(data["items"], STATUS_DETAILS):
            for entry, more in ((item["done"][0], done), (item["next"][0], nxt)):
                if entry.get("headline") != "n/a":
                    entry["details"] = [*entry.get("details", []), *more][:3]
    data["page"] = number
    data["title"] = f"도식 사례 {number - 1:02d} · {guide['label']}(보고서 도식)"
    data["section"] = "도식 마스터북"
    data["note"] = diagram_note(guide, str(data.get("governing", "")), f"report_diagrams.py build ({data['kind']})")
    data["governing"] = REPORT_GOVERNING[kind]
    data["governing2"] = f"필요한 내용: {guide['needs']}"
    data["source"] = f"본문은 예시입니다 · 보고서 도식 {data['kind']} · 쓰는 법과 넣을 내용은 슬라이드 오른쪽 밖 안내에 있습니다"
    return data


def preview_svg(family: str, form: str, guide: dict) -> str:
    """One master book page as SVG text, for the Confirm UI's diagram guide."""
    item = next((d for d in guide["diagrams"]["report_items"] if d["id"] == form), None)
    if item is not None:
        return second_governing(rd.build(report_data(item, 1), family, None, "flat"), "")
    entry = next(e for e in pages(guide) if e["form"] == form)
    svg, _warnings = cd.build_one(page_data(entry, 1), form, family, None, "flat", near=None)
    return second_governing(svg, "")


def cover_svg(family: str, near: Path, fills: dict) -> tuple[str, Path]:
    """Family cover filled with `fills`; the layout link is dropped as on the diagram pages."""
    name = "01a_cover_classic.svg" if family == "innergen_basic" else "01_cover.svg"
    base = find_template(family, name, near)
    fills = {"TITLE": "", "SUBTITLE": "", "DATE": "", "AUTHOR": "", "EVENT_NAME": "", "KEY_FIGURES": "",
             "COVER_MESSAGE": "", **fills}
    text = base.read_text(encoding="utf-8")
    for key, value in fills.items():
        text = text.replace("{{" + key + "}}", value)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ET.fromstring(text)
    _flatten_structure(root)
    return ET.tostring(root, encoding="unicode"), base


def write_spec_lock(project: Path, family: str, extra: tuple[str, ...] = ()) -> None:
    """Flat-mode spec lock with the family palette (plus `extra` colours)."""
    fam = cd.FAMILIES[family]
    colours = sorted({v.upper() for v in fam.values() if isinstance(v, str) and v.startswith("#")}
                     | {c.upper() for c in fam.get("ramp", [])} | {c.upper() for c in extra})
    (project / "spec_lock.md").write_text(
        "# spec_lock\n\n## pptx_structure\n- mode: flat\n\n## style_standard\n- version: 17\n"
        f"- family: {family}\n\n## colors\n" + "".join(f"- {c}\n" for c in colours), encoding="utf-8")


def build_family(family: str, out_root: Path, guide: dict, export: bool) -> int:
    project = out_root / f"diagram_masterbook_{family}"
    svg_dir = project / "svg_output"
    svg_dir.mkdir(parents=True, exist_ok=True)
    for old in svg_dir.glob("*.svg"):
        old.unlink()
    base = find_template(family, content_template(family, svg_dir), svg_dir)
    write_spec_lock(project, family)
    index, noted = [], 0
    notes = {1: [("이 책 쓰는 법", "내용의 관계를 먼저 정하고 그 관계의 도식 사례 쪽을 복사해 본문 글자만 바꿉니다."),
                 ("순서", "도식 사례 → 보고서 도식 → 보고 유형별 구성 → 사업 성격별 넣을 내용"),
                 ("쪽마다", "슬라이드 오른쪽 밖 상자에 언제 쓰는지·넣을 내용·거버닝 쓰는 법이 있습니다."),
                 ("본문 내용", "모두 예시입니다. 고객 수치는 가상 사례 모드(파란 글씨)로 채웁니다.")]}
    label = next(d["label"] for d in guide["designs"]["items"] if d["id"] == family)
    cover, cover_base = cover_svg(family, svg_dir, {
        "TITLE": "도식 마스터북", "SUBTITLE": f"{label} · 도식 {len(cd.FORMS) + len(guide['diagrams']['report_items'])}종 · 보고 유형·사업 성격별 구성", "DATE": guide["date"],
        "COVER_MESSAGE": "도식 · 보고 유형 · 사업 성격별 구성 기준"})
    cover_path = svg_dir / f"01_{cover_base.stem}.svg"  # the QA gate reads the layout from this name
    cover_path.write_text(cover, encoding="utf-8")
    _copy_chrome_images(cover, cover_base, cover_path)
    for number, entry in enumerate(pages(guide), 2):
        data = page_data(entry, number)
        svg, warnings = cd.build_one(data, entry["form"], family, None, "flat", near=svg_dir)
        svg = second_governing(svg, data["governing2"])
        notes[number] = data["note"]
        warnings = [w for w in warnings if not (family == "innergen_final_report" and w.startswith("글자 8.5px"))]
        path = svg_dir / f"{number:02d}_{entry['relation']}_{entry['form']}.svg"
        path.write_text(svg, encoding="utf-8")
        _copy_chrome_images(svg, base, path)
        noted += bool(warnings)
        for line in warnings:
            print(f"  WARN {path.name}: {line}")
        index.append({"page": number, "file": path.name, "form": entry["form"], "relation": entry["relation"],
                      "label": entry["guide"]["label"], "question": entry["question"]["label"],
                      "topics": entry["guide"]["topics"], "needs": entry["guide"]["needs"],
                      "avoid": entry["guide"]["avoid"], "warnings": warnings})
    for item in guide["diagrams"]["report_items"]:
        number = len(index) + 2
        data = report_data(item, number)
        errors, warnings = rd.check(data)
        if errors:
            raise SystemExit(f"[masterbook] {item['id']}: " + "; ".join(errors))
        svg = rd.build(data, family, base, "flat")
        svg = second_governing(svg, data["governing2"])
        notes[number] = data["note"]
        path = svg_dir / f"{number:02d}_report_{item['id']}.svg"
        path.write_text(svg, encoding="utf-8")
        _copy_chrome_images(svg, base, path)
        index.append({"page": number, "file": path.name, "form": item["id"], "relation": "report",
                      "label": item["label"], "question": "보고서 도식", "topics": item["topics"],
                      "needs": item["needs"], "avoid": item["avoid"], "warnings": warnings})
    for page in profile_pages():
        number = len(index) + 2
        data = {**page, "page": number, "section": "도식 마스터북", "items": [{"label": r[0]} for r in page["rows"]]}
        svg, warnings = cd.build_one(data, "table", family, None, "flat", near=svg_dir, draw=draw_profile)
        svg = second_governing(svg, page["governing2"])
        if page["kind"] == "report_type":  # section names of other deck types, not this book's own pages
            svg = svg.replace("<svg ", '<svg data-s06-exempt="section-list" ', 1)
        notes[number] = page["note"]
        path = svg_dir / f"{number:02d}_{page['id']}.svg"
        path.write_text(svg, encoding="utf-8")
        _copy_chrome_images(svg, base, path)
        warnings = [w for w in warnings if not w.startswith("글자 8.5px")]
        noted += bool(warnings)
        for line in warnings:
            print(f"  WARN {path.name}: {line}")
        index.append({"page": number, "file": path.name, "form": page["id"], "relation": page["kind"],
                      "label": page["label"], "question": "구성 기준", "warnings": warnings})
    (project / "masterbook.json").write_text(
        json.dumps({"family": family, "guide_version": guide["version"], "pages": index}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"[masterbook] {family}: 표지 + 본문 {len(index)}쪽 → {svg_dir}" + (f" (경고가 있는 쪽 {noted})" if noted else ""))
    if not export:
        return 0
    exports = project / "exports"
    exports.mkdir(exist_ok=True)
    target = exports / f"도식_마스터북_{family}_v{guide['version']}.pptx"
    revision = 2
    while target.exists():  # never overwrite an earlier book
        target = exports / f"도식_마스터북_{family}_v{guide['version']}_r{revision}.pptx"
        revision += 1
    done = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "svg_to_pptx.py"), str(project),
                           "--native-objects", "-q", "-o", str(target)])
    if done.returncode:
        print(f"[masterbook] {family}: PPTX 내보내기 실패(종료 코드 {done.returncode})")
        return done.returncode
    add_notes(target, notes, cd.FAMILIES[family]["font"].split(",")[0].strip('"\' '))
    print(f"[masterbook] {family}: {target}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the per-family diagram master book.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list the pages a master book holds")
    build = sub.add_parser("build", help="draw the pages and export the PPTX")
    build.add_argument("--family", required=True, choices=sorted(cd.FAMILIES) + ["all"])
    build.add_argument("-o", "--output", type=Path, default=REPO / "projects", help="parent folder of the book projects")
    build.add_argument("--no-export", action="store_true", help="write SVG pages only")
    args = parser.parse_args()
    guide = load_guide()
    if args.command == "list":
        for number, entry in enumerate(pages(guide), 1):
            print(f"{number:02d}  {entry['question']['label']:<14} {entry['form']:<11} {entry['guide']['label']}")
        return 0
    families = sorted(cd.FAMILIES) if args.family == "all" else [args.family]
    return max(build_family(f, args.output.resolve(), guide, not args.no_export) for f in families)


if __name__ == "__main__":
    sys.exit(main())
