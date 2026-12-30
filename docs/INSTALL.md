# Installing in Claude Code, and the packages

The steps for each tool are in the [README](../README.md#install). What agy
and Codex need besides is in [hosts/agy/README.md](../hosts/agy/README.md) and
[hosts/codex/README.md](../hosts/codex/README.md).

## Claude Code from a terminal

The same two steps as in the README, outside a session:

```
claude plugin marketplace add ianmhuang/bmc-toolkit
claude plugin install bmc-toolkit@bmc-toolkit
```

Requirements: Python 3.11 or newer on `PATH` as `python` or `python3`, and
`git`.

## The packages

A `SessionStart` hook installs the packages in `requirements.txt` into the
plugin's data directory, again only when that file changes. That holds for
every tool; where the directory is depends on the tool.

On a Python without `pip`, as Debian and Ubuntu ship it, the hook downloads one
fixed version of pip from PyPI, compares its SHA-256 with the one in
`hooks/install_deps.py`, installs the packages with it and removes it. You need
not install `pip`, and none is left on the machine.

- `curl_cffi` (MIT): HTTP client with a browser TLS fingerprint; without it
  Intel documents come from the Internet Archive instead of the publisher,
  OCP documents still download directly (both verified).
- `pypdfium2` 5.x (BSD-3-Clause or Apache-2.0): PDF text with character
  positions and bookmarks; older than 5.0 is refused.
- `pdfplumber` (MIT): cell geometry and cell text of tables (ruled, and
  drawn as cell boxes), for `table`; loaded only by that command.

## Updating

Claude Code offers an update when the version in `plugin.json` rises but does
not update third-party marketplaces on its own: enable auto-update for
`bmc-toolkit` in `/plugin` (Marketplaces tab), or run
`claude plugin update bmc-toolkit@bmc-toolkit`.

The Library stays, and so do the installed packages unless `requirements.txt`
changed. After an update that changes the extractor, `status` marks documents
`stale` and `extract --all` re-extracts them, downloading nothing.

## A development checkout

No hook runs there: install the packages yourself with
`pip install -r requirements.txt`. The rest is in
[CONTRIBUTING.md](../CONTRIBUTING.md).
