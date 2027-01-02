# Contributing

## Reporting

- A wrong answer or a wrong citation: open an issue with the **Wrong answer
  or citation** form. Give the version `claude plugin list` shows for
  `bmc-toolkit` (in agy, the one `agy plugin list` shows; in Codex,
  `codex plugin list`); the maintainer reproduces with that version.
- A missing document or version: use the **Catalog request** form.
  [docs/CATALOG.md](docs/CATALOG.md) says how the Source Catalog is kept.
- A security problem: report it privately through
  [private vulnerability reporting](https://github.com/ianmhuang/bmc-toolkit/security/advisories/new),
  not in a public issue.

Do not attach a specification document, paste more than a short excerpt of
one, or link to a copy that is not public: the repository holds none.

## Changing the code

Set up a checkout with a virtual environment in `.venv` and run the tests
from it:

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
```

Before each commit:

```
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest -q
```

On Windows the interpreter is `.venv\Scripts\python`. Tests that read PDFs
skip when `pypdfium2` or `pdfplumber` is missing, so a `python` outside
`.venv` can pass while skipping them.

GitHub Actions runs the same three on Linux, Windows and macOS for every pull
request and every push to `main` or `develop`, the tests in parallel workers.
When a test fails only there, set the environment variable `PYTEST_ADDOPTS` to
the value in `.github/workflows/test.yml` and run pytest again; the number of
workers follows your CPUs. For one of the two Windows jobs also set `TEST_PART`
to its part, `1/2` or `2/2`.

Branch from `develop` and open the pull request into `develop`; `main` only
holds released versions. The pull request carries one label, `major`,
`minor`, `patch` or `docs`; the maintainer sets it if you cannot.

The rules a review checks are in [CONVENTIONS.md](CONVENTIONS.md).
