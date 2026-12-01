# Contributing

## Reporting

- A wrong answer or a wrong citation: open an issue with the **Wrong answer
  or citation** form. Give the version `claude plugin list` shows for
  `bmc-toolkit`; the maintainer reproduces with that version.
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
skip when `pypdfium2` or `pdfplumber` is missing, so a `python` outside `.venv` can pass
while skipping them.

GitHub Actions runs the same three on Linux, Windows and macOS.

Branch from `develop` and open the pull request into `develop`; `main` only
holds released versions. The pull request carries one label, `major`,
`minor`, `patch` or `docs`; the maintainer sets it if you cannot.

The rules a review checks are in [CONVENTIONS.md](CONVENTIONS.md): a
behaviour change ships with a test that fails without it, existing tests are
not weakened, public interfaces are documented in the same change, and the
code runs on Windows, Linux and WSL.
