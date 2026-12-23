# Slide Master — 문서를 넣으면, PowerPoint에서 진짜 편집되는 PPT가 나옵니다

> **다른 PC·Codex에서 시작하기**: [사용방법·기능 안내](사용방법.md)에서 Git 설치, Codex용 ZIP 설치, 기능별 요청 예시와 업데이트 방법을 확인하세요. Windows에서는 이 폴더의 `setup-codex.cmd`를 실행하면 기존 통합 설치기가 가상환경을 만듭니다. ZIP은 작업폴더 설치 패키지이며 Codex 앱 자체는 별도로 준비합니다.

[![Output](https://img.shields.io/badge/output-native%20PPTX%20(DrawingML)-217346)](#faq)
[![Font](https://img.shields.io/badge/font-Pretendard-0b1f3a)](#한글-폰트--pretendard-고정)
[![Canvas](https://img.shields.io/badge/canvas-16%3A9%20기본%20%C2%B7%20세로형%C2%B7SNS%20포맷%20지원-4633E3)](.claude/skills/ppt-master/references/canvas-formats.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **브랜치 안내** — 이 장표 도구(Slide Master)의 기본 브랜치는 `slide-master`입니다.

> 이 저장소는 [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)(MIT)를 기반으로 한 장피엠의 커스터마이즈 워크스페이스 [byungjunjang/slide-master](https://github.com/byungjunjang/slide-master)(MIT)에 이너젠 장표 디자인과 검수 도구를 더한 것입니다. 한국어 덱 제작에 맞춰 작업 절차 커스터마이징, 완료 PPTX 검증 워크플로우) 등이 조정·추가되어 있습니다. 원 프로젝트의 라이선스와 저작권 고지는 그대로 유지합니다.

---

## 최신 사용 흐름

개요 초안을 먼저 만든 뒤 **개요 요약·수정 요청·추가 자료·디자인 선택을 한 화면에서 확인**합니다. 입력이 없으면 3분 후 자동 진행하며, 입력하면 직접 제출을 기다립니다. 저장 성공 후 창을 닫고 자료 반영·제작으로 이어집니다. [통합 화면 교육자료 v30](docs/guide/Slide_Master_단계별_사용안내_v30.pdf)에서 따라 할 수 있습니다.

## 이게 뭔가요? (1분 요약)

- **무엇**: Claude Code, Codex(ChatGPT 데스크탑 앱 포함) 같은 AI 코딩 에이전트 안에서 도는 **PPT 생성 워크플로우(스킬)** 입니다. 별도의 앱이나 웹서비스가 아니라, 채팅으로 시키면 AI가 정해진 절차를 따라 내 컴퓨터에서 파일을 만들어 줍니다.
- **입력**: PDF · DOCX · 웹 URL · Markdown · 엑셀/CSV, 혹은 그냥 **주제 한 줄**
- **출력**: PowerPoint에서 **요소 하나하나 클릭해서 고칠 수 있는 네이티브 `.pptx`** — 도형·텍스트·차트가 이미지가 아니라 진짜 PowerPoint 개체입니다. 발표자 노트, 페이지 전환, (원하면) 음성 나레이션까지 담깁니다.
- **과정**: AI가 자료를 읽고 → 브라우저 확인 페이지에서 방향·디자인을 나와 함께 정하고 → 페이지를 SVG로 한 장씩 그린 뒤 → 자체 변환기로 PPTX를 만듭니다.

사용 예:

> "projects/에 넣어둔 3분기 보고서 PDF로 임원 보고용 PPT 만들어줘"

↓ (방향/디자인 확인 후 자동 진행)

```
projects/<프로젝트>/exports/<제목>_ver1.pptx          ← PowerPoint에서 바로 열어 편집 (재수출 시 ver2, ver3…)
projects/<프로젝트>/svg_final/                        ← 브라우저로 보는 페이지별 미리보기
```

---

## 다른 AI PPT 도구와 뭐가 다른가요?

**PowerPoint에서 열어서 고칠 수 없으면 PPT가 아니다** — 이 워크플로우의 기본 철학입니다.

| 방식 | 결과물 | PowerPoint에서 요소별 편집? |
|---|---|:---:|
| 템플릿 채우기형 | 고정 템플릿에 텍스트만 채운 PPTX | 템플릿 한계 안에서만 |
| 이미지형 | 슬라이드 = 큰 그림 한 장 | ❌ 그림이라 못 고침 |
| HTML형 | 웹 기반 슬라이드 | ❌ PPTX가 아님 |
| **네이티브 편집형 (이 프로젝트)** | **진짜 DrawingML 도형·텍스트·차트** | ✅ 아무 요소나 클릭해서 편집 |

- **비용이 투명합니다** — 도구는 무료·오픈소스이고, 드는 건 내가 쓰는 AI 모델 사용료뿐입니다.
- **데이터가 로컬에 남습니다** — AI 모델과의 통신을 빼면 전 과정이 내 컴퓨터에서 실행됩니다.
- **플랫폼에 묶이지 않습니다** — Claude Code, Codex(CLI · ChatGPT 데스크탑 앱), Cursor, VS Code Copilot 등에서 동작합니다.

> **만능 요술램프는 아닙니다.** 결과 품질의 천장은 모델이 정합니다(대용량 컨텍스트의 Claude 권장). 한 번에 완벽한 덱을 기대하기보다는 — 지루한 작업 대부분을 AI가 해오고, 마지막 다듬기는 편집 가능한 PPTX 위에서 직접 하는 도구라고 생각하면 정확합니다.

---

## 어떻게 동작하나요?

```
원본 문서 → 프로젝트 생성 → [템플릿] → 전략 확인(브라우저) → [이미지 생성]
        → SVG 페이지 작성 + 라이브 프리뷰 → 품질 검사(겹침·넘침·줄바꿈 자동 검출) → 후처리 → PPTX 내보내기
```

| 단계 | 내가 하는 일 |
|---|---|
| 전략 확인 | 브라우저에 열리는 확인 페이지에서 3단계(방향 → 디자인 시스템 → 이미지/실행)로 캔버스·페이지 수·색·폰트·이미지 방식을 고릅니다. 색상 견본과 폰트 미리보기를 직접 보면서 선택. 첫 단계에서 내장 덱 템플릿(맥킨지·애플 스타일 등)을 카드로 골라 시작할 수도 있습니다 |
| 생성 중 | 라이브 프리뷰로 슬라이드가 만들어지는 걸 실시간으로 보고, 고칠 부분은 화면에 클릭 주석으로 남기면 AI가 반영 |
| 완료 후 | `exports/`의 PPTX를 열어 확인. 필요하면 채팅으로 "4페이지 차트를 막대로 바꿔줘"처럼 계속 다듬기 |

### 한글 폰트 — Pretendard 고정

모든 덱은 **Pretendard**(SIL OFL) 한 가족으로 통일됩니다. 위계는 폰트를 바꾸는 게 아니라 굵기(Medium/SemiBold/Bold)와 크기로 만듭니다. 폰트 파일은 [`.claude/skills/ppt-master/assets/fonts/Pretendard/`](.claude/skills/ppt-master/assets/fonts/Pretendard/)에 번들되어 있습니다.

> PPTX는 폰트를 내장하지 않으므로, 만든 덱을 **다른 컴퓨터에서 열 때는 그쪽에도 Pretendard 설치**가 필요합니다.

---

## 설치 (10분)

> **처음 쓰는 분은 [`설치안내.md`](설치안내.md)만 보세요.** AI에게 "https://github.com/24josh4281/innergen-slide-master/tree/slide-master 이 저장소의 slide-master 브랜치를 받아서 가상환경 설정해줘"라고 한 문장만 보내면, 설치부터 점검까지 AI가 다 합니다. 아래는 직접 설치하는 분용 상세 설명입니다.

**1단계 — Python 3.10+**

[python.org](https://www.python.org/downloads/)에서 설치할 때 **"Add to PATH" 체크** 필수. Windows는 [단계별 가이드](docs/windows-installation.md) 참고.

**2단계 — AI 에이전트**

[Claude Code](https://claude.ai/code)(CLI 또는 VS Code/JetBrains 확장) 권장 — 이 프로젝트가 가장 많이 검증된 환경입니다.

**GPT(Codex)·Gemini도 공식 지원합니다** — 같은 스킬 셋(이너젠·이너캐리 스타일, 장표 생성·템플릿 채우기·QA/QC 포함)이 호스트별로 들어 있어, 저장소 폴더를 열기만 하면 바로 적용됩니다.

| 호스트 | 스킬 셋 | 실행 규칙 |
|---|---|---|
| Claude Code | `.claude/skills/` (원본) | [`CLAUDE.md`](CLAUDE.md) |
| GPT — Codex CLI · ChatGPT 데스크탑 앱의 Codex | `.codex/skills/` (생성 스텁) | [`AGENTS.md`](AGENTS.md) |
| Gemini CLI | `.gemini/skills/` (생성 스텁) | [`GEMINI.md`](GEMINI.md) |

스텁은 원본 `.claude/skills/`를 가리키는 생성 파일입니다. 스킬을 고친 뒤에는 `python .claude/skills/ppt-master/scripts/sync_codex_stubs.py`로 두 스텁 셋을 함께 다시 만듭니다(직접 수정 금지).

그 밖에 Cursor, VS Code Copilot 등 파일 읽기/쓰기 + 명령 실행이 되는 에이전트라면 동작합니다.

**3단계 — 저장소 받기 + 가상환경 설정**

```bash
git clone -b slide-master https://github.com/24josh4281/innergen-slide-master.git slide-master
cd slide-master
```

설정 스크립트 한 번으로 아래 과정이 모두 끝납니다. 여러 번 실행해도 안전합니다.

1. (Python이 없으면 winget으로 설치)
2. `.venv` 생성 → 의존성 설치
3. 번들 폰트(Pretendard · IBM Plex Sans KR · 나눔스퀘어 네오) 사용자 설치
4. Codex/Gemini 스킬 스텁 동기화
5. **부가 도구 자동 설치**: playwright + Chromium, OfficeCLI, Codex CLI. npm이 없으면 Node.js LTS를 먼저 설치합니다
6. **claude.ai 채팅 스킬·Claude Design 디자인 시스템 빌드**
7. **git pull 자동 갱신 훅 등록**: 이후 pull 때마다 의존성 변경과 claude.ai 번들 재빌드를 자동으로 처리합니다
8. **시험 장표 2쪽 PPTX 내보내기**
9. 마지막에 한국어 **설치 결과** 표 출력

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

```bash
sh setup.sh
```

옵션: `--skip-fonts`(폰트 설치 생략) · `--skip-extras`(부가 도구 생략) · `--skip-claude-bundles`(claude.ai 번들·훅 생략) · `--recreate`(`.venv` 새로 만들기) · `--check`(설치 없이 시험 장표까지 점검). 에이전트는 `.venv`가 있으면 그 Python으로 스크립트를 실행합니다.

받은 폴더를 에이전트에서 엽니다 — IDE형이면 File → Open Folder, CLI형이면 폴더에서 `claude` / `codex` / `gemini` 실행. 그다음 "이너젠 스타일로 이 자료 컨설팅 장표 만들어줘"처럼 요청하면 됩니다.

**claude.ai 채팅·Cowork · Claude Design에 반영하기** — 채팅과 Claude Design은 이 폴더를 직접 읽지 못하고, 스킬·디자인 시스템이 각자의 claude.ai 계정(또는 조직) 안에 저장됩니다. 그래서 설정 스크립트가 올릴 파일 두 개를 자동으로 만들고, 언제 다시 올려야 하는지 알려 줍니다.

| 대상 | 자동 생성 파일 | 올리는 곳 |
|---|---|---|
| claude.ai 채팅·Cowork | `OUTPUTS/claude-chat-skill/innergen-deck.zip` — 디자인 5종 템플릿(네이비 헤더·블루 바·라임 포인트·다크 커버·이너캐리), SVG→PPTX 변환기, 이너젠 QA/QC, 규칙 문서 | **설정 → Capabilities(기능) → Skills → Upload skill** (기존 `innergen-deck`이 있으면 지우고 새로 올림) |
| Claude Design | `OUTPUTS/claude-design/innergen-design-system.zip` — 색·글자 토큰(CSS/JSON), 로고, 다섯 계열(이너젠 네이비 헤더·블루 바·라임 포인트·다크 커버, 이너캐리) 레이아웃 SVG, 미리보기 카드 24장, 규칙 문서. 폰트 파일은 업로드 한도(10 MB) 때문에 빼고, 대체 글꼴은 맑은 고딕입니다 | **claude.ai/design → 디자인 시스템** 새로 만들기(처음) 또는 INNerGEN 업데이트에 ZIP·폴더 첨부 |
| ChatGPT 채팅·Work 프로젝트 | `OUTPUTS/chatgpt-package/innergen-deck-chatgpt.zip`(채팅 스킬 + ChatGPT 실행 안내) · `chatgpt-project-instructions.txt` — `build_chatgpt_package.py`로 생성. 코드 실행 기능이 켜져 있어야 합니다 | ChatGPT **프로젝트** 지침에 txt 붙여 넣기, 파일에 ZIP 올리기 |

- **자동 갱신**: 설정 스크립트가 `git config core.hooksPath .githooks`를 켭니다. 이후 `git pull`마다 원본이 바뀌었으면 두 파일을 다시 만들고(바뀐 게 없으면 1초 안에 넘어감) "업로드 필요"를 출력합니다. 직접 확인은 `python .claude/skills/ppt-master/scripts/claude_bundles.py status`.
- **올린 뒤**: `python .claude/skills/ppt-master/scripts/claude_bundles.py mark-uploaded all` — 다음 변경 전까지 알림이 멈춥니다(이 PC 기준 기록, `OUTPUTS/claude-bundles-state.json`).
- **같은 Team/Enterprise 조직이면**: 관리자 한 명이 조직 스킬과 조직 공유 디자인 시스템으로 한 번 올리면 구성원은 따로 올릴 필요가 없습니다. `slide-master`에 push할 때마다 GitHub Actions(`.github/workflows/claude-bundles.yml`)가 두 ZIP을 Release **`claude-bundles`**에 최신으로 올려 두므로, 관리자는 저장소를 받지 않아도 그 파일로 교체하면 됩니다.
- **개인 계정이면**: 각자 위 두 파일을 한 번 올리고, 알림이 뜰 때만 다시 올립니다.
- 채팅판에는 확인 UI·AI 이미지 생성·나레이션·PowerPoint 렌더 검증이 없고, PPT 구조는 flat(사용자 정의 마스터 없음)입니다. Claude Design은 스킬이 아니라 디자인 시스템(색·글꼴·레이아웃 기준)으로 반영됩니다.
- 따로 만들 때: `build_chat_skill.py`(채팅 스킬만) · `build_design_system.py`(디자인 시스템만. 글꼴 파일은 기본 제외 — 없으면 맑은 고딕으로 표시, `--with-fonts`로 포함). 설정 때 건너뛰려면 `--skip-claude-bundles`.

**4단계 (선택) — AI 이미지 생성**

설정 스크립트가 Codex CLI까지 설치하므로 보통은 `codex login` 한 번이면 됩니다. 설치 결과에 [사용자 할 일]로 표시됩니다. 직접 설치하거나 API 키를 쓰려면 아래 둘 중 하나를 하세요:

```bash
# A) Codex CLI OAuth (API 키 불필요)
npm install -g @openai/codex
codex login

# B) API 키 — 환경변수 또는 .env에 OPENAI_API_KEY / GEMINI_API_KEY 등
```

**5단계 (선택) — 수출 PPTX 검증 도구**

설정 스크립트가 자동으로 설치합니다. 직접 설치할 때만 아래를 실행하세요. [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI)는 내보낸 PPTX의 패키지 무결성·텍스트 넘침·렌더링을 자동 점검하며, 템플릿 채우기 검증에 필수입니다:

```bash
npm install -g @officecli/officecli@1.0.135
```

> Windows에 PowerPoint가 설치되어 있으면 검증 스크린샷이 **실제 PowerPoint 렌더링**으로 찍힙니다(가장 정확). 없어도 내장 렌더러로 동작합니다.

---

## 가장 흔한 사용 패턴

전부 채팅에 자연어로 말하면 됩니다 — 워크플로우 선택은 AI가 알아서 합니다.

| 상황 | 이렇게 말하면 | 내부 경로 |
|---|---|---|
| 자료로 새 덱 만들기 | "이 PDF(경로)로 PPT 만들어줘" | 메인 파이프라인 |
| 주제만 있고 자료가 없음 | "국내 이차전지 시장 동향 PPT 만들어줘" | 웹 리서치 후 메인 파이프라인 |
| 갖고 있는 PPTX 템플릿에 내용 채우기 | "이 템플릿 PPTX에 이 내용 채워서 만들어줘" | [`ppt-template-fill`](.claude/skills/ppt-template-fill/SKILL.md) 스킬 — 원본 디자인 그대로, SVG 안 거침, OfficeCLI 검증 루프 내장 |
| 기존 PPT를 페이지 그대로 예쁘게 | "이 PPT 문구/순서 유지하고 레이아웃만 개선해줘" | [`beautify-pptx`](.claude/skills/ppt-master/workflows/beautify-pptx.md) — 1:1 유지 |
| 완성 덱에 노트·나레이션·전환 추가 | "이 PPTX에 발표자 노트랑 음성 나레이션 넣어줘" | [`native-enhance-pptx`](.claude/skills/ppt-master/workflows/native-enhance-pptx.md) |
| PPTX/디자인을 재사용 템플릿으로 | "이 덱으로 재사용 템플릿 만들어줘" | [`create-template`](.claude/skills/ppt-master/workflows/create-template.md) |
| 내보낸 PPTX 품질 점검 | "수출된 PPTX 검증해줘" | [`verify-pptx-export`](.claude/skills/ppt-master/workflows/verify-pptx-export.md) — OfficeCLI로 스키마·넘침·렌더 확인 |
| 생성된 페이지 시각 자체 검토 | "페이지별로 시각 검토 돌려줘" | [`visual-review`](.claude/skills/ppt-master/workflows/visual-review.md) |

---

## 실전 시나리오

**A. 보고서 PDF → 임원 보고 덱**

```
projects/q3/sources/실적보고.pdf 로 10페이지 내외 임원 보고 PPT 만들어줘.
핵심 KPI 강조하고, 톤은 절제된 컨설팅 스타일로.
```

**B. 주제 한 줄 → 리서치 + 강의 덱**

```
"RAG가 뭔지 비개발자에게 설명하는 PPT" 만들어줘. 자료는 네가 조사해서.
```

**C. 회사 표준 템플릿 + 새 내용**

```
sources/회사표준템플릿.pptx 디자인 그대로 쓰고,
아래 붙여넣는 기획안 내용으로 채워줘. 안 맞는 페이지는 빼도 돼.
```

**D. 만든 덱 다듬기 → 재수출 → 검증**

```
(라이브 프리뷰에서 3페이지에 "간격 넓혀줘" 주석 남긴 뒤)
주석 반영해서 다시 내보내고, 수출본 검증까지 돌려줘.
```

---

## FAQ

**Q. 진짜 편집이 되나요, 그림을 PPT에 붙인 건 아닌가요?**

**A.** 진짜 편집됩니다. SVG를 DrawingML로 직접 변환하므로 텍스트 상자·도형·차트가 전부 네이티브 PowerPoint 개체입니다. 색·위치·문구 모두 PowerPoint에서 수정 가능합니다. 차트/표를 데이터가 연결된 진짜 PowerPoint 차트 개체로 뽑는 옵션(`--native-objects`)도 있습니다.

**Q. 결과가 마음에 안 들면요?**

**A.** 4중 안전망이 있습니다 — ① 생성 직후 **자동 지오메트리 게이트**: 텍스트 겹침·캔버스 이탈·어색한 줄바꿈을 글리프 폭 산수로 검출해 AI가 스스로 수정합니다(플래그된 페이지는 픽셀 렌더로 한 번 더 육안 확인), ② 생성 중 라이브 프리뷰에서 클릭 주석으로 즉시 수정 요청, ③ 명시 요청 시 페이지별 AI 시각 자체검토(`visual-review`), ④ 수출 후 OfficeCLI 검증(`verify-pptx-export`)으로 텍스트 넘침·패키지 오류를 자동 검출. 그리고 최종 결과물이 편집 가능한 PPTX라서 언제든 직접 고칠 수 있습니다.

**Q. 우리 회사 템플릿/브랜드 컬러를 쓸 수 있나요?**

**A.** 네, 두 가지 방법으로요. 기존 PPTX에 내용만 채우는 건 template-fill(디자인 원본 유지), 브랜드 아이덴티티(색/폰트/로고)를 재사용 프리셋으로 만드는 건 create-brand/create-template 워크플로우입니다. 자세한 건 [템플릿 가이드](docs/templates-guide.md) 참고.

**Q. 비용은 얼마나 드나요?**

**A.** 도구 자체는 무료입니다. 드는 건 연결한 AI 모델 사용료뿐이고, 덱 분량·이미지 생성 여부에 따라 달라집니다. 모델 선택 팁은 [FAQ 문서](docs/faq.md) 참고.

**Q. 내 문서가 어딘가에 업로드되나요?**

**A.** AI 모델과의 대화에 들어가는 내용 외에는 전부 로컬에서 처리됩니다. 변환·생성·수출 스크립트는 모두 내 컴퓨터에서 실행됩니다.

**Q. 이 저장소는 어떻게 업데이트하나요?**

**A.** 업스트림([hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)) 최신화가 필요하면 새로 받은 뒤 `projects/`와 로컬 커스텀을 옮기는 방식을 씁니다. 이 워크스페이스는 개인 커스터마이즈가 섞여 있어 단순 `git pull` 대상이 아닙니다.

---

## 폴더 구조

| 경로 | 내용 |
|---|---|
| [`CLAUDE.md`](CLAUDE.md) | AI 에이전트가 읽는 프로젝트 진입점 (라우팅 경계·폰트 정책) |
| [`.claude/skills/ppt-master/`](.claude/skills/ppt-master/) | 워크플로우 본체 — [`SKILL.md`](.claude/skills/ppt-master/SKILL.md)(절차 권위), `references/`(역할 정의), `scripts/`(변환·검사 도구), `workflows/`(독립 워크플로우), `templates/`(레이아웃·브랜드·아이콘) |
| `projects/` | 내 작업 공간 — 프로젝트별 원본·SVG·수출 PPTX가 여기 생김 |
| [`docs/`](docs/) | 사용자 문서 (FAQ · 설치 · 기술 설계 · 템플릿 가이드) |

---

## 문서

| | 문서 | 내용 |
|---|---|---|
| 📘 | [Getting Started](docs/getting-started.md) | 첫 덱 만들기 3단계, 템플릿·프리뷰·애니메이션·나레이션 사용법 |
| 🪟 | [Windows Installation](docs/windows-installation.md) | Windows 단계별 설치 가이드 |
| ❓ | [FAQ](docs/faq.md) | 모델 선택, 비용, 레이아웃 문제 해결 |
| 🆚 | [Why PPT Master](docs/why-ppt-master.md) | Gamma·Copilot 등 다른 도구와의 비교 |
| 🏗️ | [Technical Design](docs/technical-design.md) | 아키텍처, 왜 SVG를 거치는가 |
| 🎨 | [Templates Guide](docs/templates-guide.md) | 브랜드/레이아웃/덱 템플릿 만들고 쓰기 |
| 🔊 | [Audio Narration](docs/audio-narration.md) | 음성 나레이션·자동 넘김 덱 만들기 |
| 📖 | [SKILL.md](.claude/skills/ppt-master/SKILL.md) | 핵심 워크플로우 규칙 (AI가 따르는 절차 원문) |

---

## 기술 스택

- **Python 3.10+** — 변환·검사·후처리 스크립트 전부
- **자체 SVG → DrawingML 변환기** — 래스터화 없이 네이티브 PPTX 생성
- **Pretendard** (SIL OFL) — 전 덱 고정 폰트, 저장소에 번들
- **Playwright + Chromium** — 지오메트리 게이트의 선별 픽셀 확인·시각 검토용 페이지 렌더링 (선택 — 없으면 정적 검사만 동작)
- **OfficeCLI 1.0.135** — 수출 PPTX 스키마 검증·넘침 검출·렌더 확인 (선택)
- **Tabler / Phosphor / Simple Icons** — 내장 아이콘 라이브러리

## 라이선스

[MIT](LICENSE). 이 저장소는 [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master) (MIT, Copyright © Hugo He)와 이를 커스터마이즈한 [byungjunjang/slide-master](https://github.com/byungjunjang/slide-master) (MIT)를 바탕으로 하며, 원 프로젝트의 라이선스 전문과 저작권 고지를 유지합니다. 아이콘·폰트 등 번들 자산은 각자의 라이선스(SIL OFL 등)를 따릅니다.

외부 저장소에서 가져와 개작한 스킬은 각 디렉토리에 업스트림 라이선스 전문을 동봉합니다.

- [`.claude/skills/codex-image/`](.claude/skills/codex-image/) — [wjb127/codex-image](https://github.com/wjb127/codex-image) 기반 (MIT, Copyright © wjb127)
- [`.claude/skills/diagram-design/`](.claude/skills/diagram-design/) — [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) 기반 (MIT, Copyright © Cathryn Lavery)
