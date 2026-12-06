"""``aew doctor`` reports absence and damage instead of degrading silently (register E2 coverage): a missing git, a
missing module, a PyYAML without libyaml, and an engine that fails to open each show up as a named check."""

from __future__ import annotations

import builtins
import os
import shutil

import pytest
from conftest import IS_WINDOWS

from aew import doctor, util
from aew.engine.readiness import _model_refs_doctor
from aew.harness.opencode.adapter import BIN_ENV


def _by_name(checks):
    return {c["check"]: c for c in checks}


def test_a_missing_git_fails_by_name(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    git = _by_name(doctor.environment_checks())["git"]
    assert git["status"] == "FAIL" and "not found on PATH" in git["detail"]


@pytest.mark.skipif(IS_WINDOWS, reason="a POSIX shell script stands in for git")
def test_a_git_that_never_answers_fails_by_name_and_never_hangs_doctor(tmp_path, monkeypatch):
    git = tmp_path / "git"
    git.write_text("#!/bin/sh\nsleep 5\n", encoding="utf-8")
    os.chmod(git, 0o700)
    monkeypatch.setattr(shutil, "which", lambda name: str(git) if name == "git" else None)
    monkeypatch.setattr(doctor, "GIT_TIMEOUT_S", 0.5)
    # The detail comes only from the timeout firing; a doctor that waited would read the fake's empty answer at 5s
    found = _by_name(doctor.environment_checks())["git"]
    assert found["status"] == "FAIL" and "did not answer within 0.5s" in found["detail"]


@pytest.mark.parametrize("what", ["a directory", "a file this account cannot execute"])
def test_a_harness_binary_that_cannot_run_is_never_a_pass(tmp_path, monkeypatch, what):
    binary = tmp_path / "opencode"
    if what == "a directory":
        binary.mkdir()
    else:
        binary.write_bytes(b"not a program")
        os.chmod(binary, 0o644)
        if IS_WINDOWS:
            pytest.skip("Windows has no execute bit")
    monkeypatch.setenv(BIN_ENV, str(binary))
    found = _by_name(doctor.environment_checks())["harness"]
    assert found["status"] == "WARN" and found["detail"].startswith("harness launches will fail here"), found


def test_a_missing_module_fails_by_name(monkeypatch):
    real = builtins.__import__

    def no_jsonschema(name, *args, **kwargs):
        if name == "jsonschema":
            raise ImportError("No module named 'jsonschema'")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_jsonschema)
    checks = _by_name(doctor.environment_checks())
    assert checks["module:jsonschema"] == {"check": "module:jsonschema", "status": "FAIL",
                                           "detail": "No module named 'jsonschema'"}
    assert checks["module:yaml"]["status"] == "PASS"


def test_a_pyyaml_without_libyaml_is_a_warning_not_a_failure(monkeypatch):
    monkeypatch.setattr(util, "yaml_backend", lambda: "pure-python")
    yaml = _by_name(doctor.environment_checks())["yaml"]
    assert yaml["status"] == "WARN" and "libyaml" in yaml["detail"]


def test_outside_a_project_the_project_check_is_unavailable_and_the_report_renders(tmp_path):
    report = doctor.run(str(tmp_path))
    project = _by_name(report["checks"])["project"]
    assert project["status"] == "UNAVAILABLE" and project["detail"].startswith("PROJECT_NOT_FOUND")
    text = doctor.render(report)
    lines = text.splitlines()
    assert lines[0] == f"aew {report['aew_version']} (spec set {report['spec_set']})"
    assert lines[-1] == f"doctor: {report['failures']} failure(s)"
    assert any(line.startswith("project") and "UNAVAILABLE" in line for line in lines)


def test_model_refs_refusal_is_reported_by_the_doctor_with_the_policy_fix():
    status, detail = _model_refs_doctor(
        {"harness": "opencode", "profiles": {"standard": {"model": "openai/<id"}}}
    )
    assert status == "FAIL"
    assert "profiles.standard.model" in detail
    assert "openai/<id" in detail
    assert "opencode models" in detail
    assert "full provider/model ID" in detail
    assert "dispatch with these profiles is refused" in detail


def test_model_refs_refusal_of_a_placeholder_provider_is_followed_by_a_pass():
    """The provider key's advice (the provider id alone) is accepted by the doctor, with the reference not doubled."""
    status, detail = _model_refs_doctor(
        {"harness": "opencode", "profiles": {"standard": {"provider": "<provider>", "model": "gpt-x"}}})
    assert status == "FAIL" and "profiles.standard.provider" in detail and "provider id alone" in detail
    status, detail = _model_refs_doctor(
        {"harness": "opencode", "profiles": {"standard": {"provider": "openai", "model": "gpt-x"}}})
    assert (status, detail) == ("PASS", "the harness is given standard: openai/gpt-x")
