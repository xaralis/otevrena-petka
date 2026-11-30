"""deploy/ (what runs when) and docs/DATA-SOURCES.md (section Joby) describe the same jobs."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "deploy"
DOC = ROOT / "docs" / "DATA-SOURCES.md"


def _manifests():
    kust = yaml.safe_load((DEPLOY / "kustomization.yaml").read_text())
    for name in kust["resources"]:
        yield from (d for d in yaml.safe_load_all((DEPLOY / name).read_text()) if d)


def _cronjobs() -> dict[str, dict]:
    return {d["metadata"]["name"]: d for d in _manifests() if d["kind"] == "CronJob"}


def _command(cronjob: dict) -> str:
    cmd = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]["command"]
    line = cmd[-1] if cmd[0] == "sh" else " ".join(cmd)
    return re.sub(r"^(sleep \d+; )?(exec )?usneseni ", "", line)


def _doc_rows() -> dict[str, tuple[str, str]]:
    """CronJob -> (schedule, command) from the table under „## Joby“."""
    text = DOC.read_text()
    section = text.split("\n## Joby\n", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not cells[0].startswith("`"):
            continue
        rows[cells[0].strip("`")] = (cells[1].strip("`"), cells[3].strip("`"))
    return rows


def test_every_cronjob_is_documented_and_every_row_exists():
    assert set(_cronjobs()) == set(_doc_rows())


def test_documented_schedule_and_command_match():
    rows = _doc_rows()
    for name, cj in _cronjobs().items():
        assert rows[name] == (cj["spec"]["schedule"], _command(cj)), name


def test_base_is_cluster_neutral():
    for d in _manifests():
        assert "namespace" not in d["metadata"], d["metadata"]["name"]
        assert d["kind"] != "Secret"
        spec = d["spec"]
        pod = spec["jobTemplate"]["spec"]["template"]["spec"] if d["kind"] == "CronJob" else spec["template"]["spec"]
        if d["kind"] == "CronJob":
            assert spec["timeZone"] == "Europe/Prague"
            assert spec["concurrencyPolicy"] == "Forbid"
        for c in pod["containers"]:
            assert c["image"] == "app-image", "the overlay pins the image"
            for e in c.get("env", []):
                assert "value" not in e or "$(" in e["value"], f"{c['name']}: {e['name']} hard-coded"
