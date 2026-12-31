# bmc-toolkit

Claude Code plugin. Layout: `.claude-plugin/` (manifest, marketplace),
`skills/<name>/` (SKILL.md, the `guides/` it sends a Session to, and a
launcher under `scripts/`), `bmc_toolkit/` (the Python package the launchers
import), `hooks/` (SessionStart dependency install, Stop notes record),
`tests/`, and `hosts/` (Host Adapters for other AI tools, see
`hosts/README.md`; agy's also owns `.antigravity-plugin/`, `hooks.json` and
`rules/` at the root, Codex's `.codex-plugin/` and `.agents/`).

- Code, comments, commit messages and docs are in English.
- Run `ruff check .`, `ruff format --check .` and `python -m pytest -q` before
  committing; GitHub Actions runs the same three.
- `bmc_toolkit/` core logic is standard library only; `curl_cffi` and
  `pdfplumber` are imported lazily inside the commands that need them.

## How changes land

The maintainer's changes go through acceptance criteria approved by the
owner before any code, an independent review with its own tests, and a
sandbox validation, then a squash merge. Contributors open a pull request;
the checks in `.github/workflows/test.yml` and the rules in CONVENTIONS.md
are what a review looks for.

@AGENTS.md
@CONVENTIONS.md
