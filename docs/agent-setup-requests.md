# Agent Setup and Update Requests (new PC)

Agent procedure for install, "가상환경 설정해줘", status and update requests. Moved
out of `CLAUDE.md` so it is read only when such a request arrives; `CLAUDE.md`,
`AGENTS.md` and `GEMINI.md` point here.

Users are non-technical; they typically give only the git URL and ask to install it or
to "가상환경 설정해줘". The user guide is [`설치안내.md`](../설치안내.md).

1. **Clone branch `slide-master`**:
   `git clone -b slide-master https://github.com/24josh4281/innergen-slide-master.git slide-master`.
   `slide-master` is the default and only branch, so a plain clone works.
   On Windows without git:
   `winget install -e --id Git.Git`.
2. **Run setup from the repository root** —
   `powershell -ExecutionPolicy Bypass -File .\setup.ps1` (Windows) or `sh setup.sh`.
   It is idempotent and installs everything itself (Python via winget, `.venv`,
   fonts, playwright + Chromium, Node.js LTS, OfficeCLI, Codex CLI, claude.ai
   bundles, git hooks), then exports a self-test deck. Allow several minutes; do
   not replace it with manual steps.
3. **Relay the final `설치 결과` block in plain Korean**, without commands the user
   does not need. For a `사용자 할 일` row, say exactly what to do: `codex login` is
   the user's own browser sign-in — never enter credentials for them. For
   claude.ai chat / Claude Design, follow [`설치안내.md`](../설치안내.md) §4.
4. **Hand off**: tell the user to open the cloned folder in their agent and give the
   example request printed by setup.
5. **Status / update**: "설치 점검해줘" → `setup.ps1 --check` (`sh setup.sh --check`);
   "최신으로 업데이트해줘" → `python .claude/skills/ppt-master/scripts/update_repo.py`
   (pull + dependency sync; the git hooks rebuild the claude.ai bundles), then
   `--check`. Any failed check → re-run setup.
