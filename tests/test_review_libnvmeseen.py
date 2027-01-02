"""Reviewer's acceptance test for the libnvme v1.17.1 release
(fix/t133-libnvme-1.17.1, AC-1).

``refresh`` runs over the shipped Source Catalog with stand-in remotes. The
test holds no copy of ``tag_seen``: it asks whether v1.17.1 is still news, so
raising the entry for a later release does not break it."""

import tomllib
from pathlib import Path

from bmc_toolkit.spec import cli, watch

SHIPPED = Path(__file__).resolve().parents[1] / "bmc_toolkit" / "spec" / "catalog.toml"
LIBNVME = "https://github.com/linux-nvme/libnvme.git"
# Every source of documents; the repositories are still asked.
SKIP = [
    arg
    for source in ("dmtf", "nvme", "ocp", "rfc", "github")
    for arg in ("--skip-source", source)
]


def test_ac1_libnvme_1_17_1_is_no_longer_news(monkeypatch, tmp_path, capsys):
    repos = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))["repos"]
    # Every other remote has exactly the release its entry names.
    tags = {r["url"]: [r["tag_seen"]] for r in repos if "tag_seen" in r}
    asked = []

    def remote_tags(url):
        asked.append(url)
        return tags[url]

    monkeypatch.setenv("BMC_SPEC_LIBRARY", str(tmp_path / "lib"))
    monkeypatch.setattr(watch, "remote_tags", remote_tags)

    def released():
        asked.clear()
        status = cli.main(["refresh", *SKIP])
        out = capsys.readouterr().out
        assert status == 0, out
        assert asked.count(LIBNVME) == 1, asked
        return [ln for ln in out.splitlines() if ln.startswith("released ")]

    tags[LIBNVME] = ["v1.16.2", "v1.17", "v1.17.1"]
    assert released() == []

    # The entry is still watched: a later release is reported.
    tags[LIBNVME] = ["v1.17", "v1.17.1", "v9999.0"]
    lines = released()
    assert len(lines) == 1, lines
    assert lines[0].startswith("released libnvme v9999.0:"), lines
