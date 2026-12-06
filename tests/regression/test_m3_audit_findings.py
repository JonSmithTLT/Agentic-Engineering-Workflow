"""Findings of the M3 read-only audit (`docs/archive/reviews/m3-audit-findings.md`) that change code.

Each regression was written, and seen failing, before its fix. X1 and X2 came from the dogfood and live with its
findings (`test_m3_dogfood_findings.py`).
"""

from __future__ import annotations

from aewflow import sample_project


def _doctor(p) -> dict:
    return {c["check"]: c for c in p.ok("doctor", "--json")["checks"]}


def test_doctor_says_whether_yaml_runs_on_libyaml(tmp_path, monkeypatch):
    """A2. Step 7's 3.8-5.9x speed-up (m3-performance.md P1) depends on PyYAML being built with libyaml, and AEW
    falls back to pure Python without a word, so a target machine without it (the offline Rocky 8 wheelhouse is
    unverified) would be several times slower with nothing saying why."""
    from aew import util

    p = sample_project(tmp_path)
    yaml_check = _doctor(p)["yaml"]
    assert yaml_check["status"] == ("PASS" if util.yaml_backend() == "libyaml" else "WARN"), yaml_check
    assert util.yaml_backend() in yaml_check["detail"]

    import yaml

    monkeypatch.setattr(util, "_SafeLoader", yaml.SafeLoader)  # PyYAML without libyaml
    assert util.yaml_backend() == "pure-python"


def test_aew_guide_explains_this_projects_flow_from_its_own_policy(tmp_path):
    """F16 (operator, 2026-09-30), from audit X4 and the dogfood: the Lead learned AEW by trial and error. `aew guide`
    prints how work flows in this project, from its own policy; `aew opencode` puts it in the Lead's system text."""
    p = sample_project(tmp_path)
    res = p.aew("guide", "core")  # E231: the core, which `aew opencode` puts in the Lead's system text
    assert res.returncode == 0, res.stderr
    text = res.stdout
    assert text.startswith("# How work gets done in AEW: the Lead's guide")
    assert p.ok("guide", "core", "--json")["text"] == text.rstrip("\n") + "\n"
    assert "the implementer's local checks pass on the change as submitted (`unit`)" in text  # this project's checks
    assert "Checks not configured yet" not in text  # the sample project configures `unit`
    classes = p.aew("guide", "classes").stdout  # a section, from the same project's policy
    assert "**Class 0 is still evidenced.**" in classes
    assert "`aew guide classes`" in p.aew("guide").stdout  # with no section, it lists them
    listed = p.ok("guide", "--json")["sections"]  # each entry has the same shape (review of #593, n2)
    assert listed[0]["name"] == "core" and all(set(e) == {"name", "topic", "when"} for e in listed)
