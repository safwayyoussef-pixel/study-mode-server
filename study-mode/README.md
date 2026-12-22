# Study Mode

One MCP server plus plugin packaging for Claude and ChatGPT/Codex.

## How it works
1. `start_study` reads the sources and starts a background run. `get_study` returns progress and the report.
2. Study call: sources in, notes and key facts out. Each fact's quote is checked against its source.
3. Examiner call: a fresh conversation that sees the sources, not the notes. 8-12 questions, 2+ practical.
4. Answer call: a fresh conversation that sees only the notes and the questions.
5. Grading call: sources, answer key, answers. The key is never written to disk or returned.
6. Failed topics only: restudy, new questions. Code stops at 90% or round 3 and writes the verdict.

"Overall" is the latest score of every round-1 topic, so passing 2 retried questions is not 100% of a new exam.

## The separate examiner
The server calls the model API itself with your key, billed separately from a ChatGPT or Claude subscription.
The examiner is a separate conversation, not a separate model: in each version it shares the studier's blind spots.
Costs below are estimates, not measured; each report shows actual tokens. Large sources cost more.

## Two versions: Luna and Sol (OpenAI key only)
One server serves both. Each version uses one model for studying, examining, answering and grading.

| Version | Model | Rough cost for 10 pages: 1 round / 3 rounds |
|---|---|---|
| Study Mode Luna | gpt-6-luna | $0.01 / $0.03 |
| Study Mode Sol | gpt-6.2-sol | $0.18 / $0.50 |

Each has its own sessions and limits, so the same source gets up to 3 rounds in each (and the daily limit
of 20 applies to each). A Luna result and a Sol result are separate exams; each report names its model.

## 1. Run the server
claude.ai and ChatGPT need a public HTTPS address. Deploy `server/` (it has a Dockerfile) to a container host:

- `OPENAI_API_KEY` (in the host's secret settings, never in a file)
- `STUDY_MODE_VARIANTS` = `sol,luna`
- `STUDY_MODE_TOKEN` = `python -c "import secrets;print(secrets.token_urlsafe(24))"`
- `STUDY_MODE_PUBLIC_HOST` = your host name only, e.g. `study.example.com`
- a persistent volume at `/data` (writable by the container user). Run exactly one instance.

Your addresses are `https://HOST/mcp/TOKEN/luna` and `https://HOST/mcp/TOKEN/sol`. Anyone who has one can
spend your API credit. Keep them private. Set a spend limit in your OpenAI console.

## 2. Build the plugins with your address
    python package.py --url https://HOST/mcp/TOKEN

(No `/luna` or `/sol` here; the script adds them.) The ZIPs in `dist/` contain your private address: do not share them.

## 3. Install

**claude.ai / Claude app** (in a browser)
1. Open https://claude.ai/customize/plugins/yours, choose Add > Upload plugin.
2. Upload `study-mode-luna-claude-upload.zip`, then again with `study-mode-sol-claude-upload.zip`.
3. Open each plugin and connect its server under Connectors.
Without the plugins: https://claude.ai/customize/connectors > + Add > Add custom connector > paste each address.

**Claude Code**: unzip `study-mode-claude-code.zip` into a folder, then:

    claude plugin marketplace add ./that-folder
    claude plugin install study-mode-luna@study-mode-local
    claude plugin install study-mode-sol@study-mode-local

**ChatGPT web**: https://chatgpt.com/plugins > + > Add custom MCP server. Paste the `/luna` address, choose
no authentication, accept the risk notice, Create as a plugin. Repeat with the `/sol` address. Name them
Study Mode Luna and Study Mode Sol. This adds the tools without the logo or skill.

**ChatGPT desktop / Codex CLI**: unzip `study-mode-chatgpt-codex.zip` into a folder, then:

    codex plugin marketplace add ./that-folder
    codex plugin add study-mode-luna@study-mode-local
    codex plugin add study-mode-sol@study-mode-local

For the desktop app, restart it and install from "Study Mode (local)".

If you installed the earlier single "Study Mode" plugin, remove it first.

## Single-model setup (optional)
Leave `STUDY_MODE_VARIANTS` unset and use `STUDY_MODE_PROVIDER` (`anthropic` or `openai`),
`STUDY_MODE_EXAM_PROVIDER`, `STUDY_MODE_STUDY_MODEL` and `STUDY_MODE_EXAM_MODEL`. The address is then
`https://HOST/mcp/TOKEN` and you build with `python package.py --url ADDRESS --single`.

## Local-only mode (Claude Code, Codex)
Run `python -m study_mode.server --variant luna` (or `sol`) over stdio with `STUDY_MODE_FILES_DIR` to let it read files from one folder.

## Limits of the guarantees
- The round limit applies per set of sources for 30 days. Changing the sources starts a new study.
- The chat model reports the result. The verdict is computed in code, but code cannot stop a chat from misquoting it.
- For short sources the notes can be close to a copy of the source.
- The answering model has training knowledge, so a pass does not prove it learned the point from your source.
- In Claude, an uploaded file reaches the server as text copied by the chat model (Claude's file transfer
  extension currently requires a directory listing). ChatGPT passes the real file.
- Web and file content is marked as untrusted and no study model has tools. That lowers prompt-injection risk;
  it does not remove it (a page could still try to sway grades).
- The server never runs code from sources or answers. Practical tasks are graded by reading.
- Before submitting to either public directory: add a privacy policy URL, real author details, OAuth, and for
  OpenAI the `com.openai` auth block in `mcp.json` (it hides the server in Codex CLI 0.179.0).

## Tests
    pip install -r server/requirements.txt
    python -m unittest tests/test_rules.py
    python tests/e2e.py      # needs internet (raw.githubusercontent.com) and files/handout.docx

Both use a scripted stand-in model (`tests/fake.py`). The reports in `examples/` are from it: their PASSED
verdicts show the loop works, not that any AI learned anything.
