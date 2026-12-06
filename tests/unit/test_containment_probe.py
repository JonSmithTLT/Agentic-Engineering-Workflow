"""The launch self-test's judgement (STG-05 CB-12, rows 1 to 6), on synthetic probe output.

Pure: nothing starts bubblewrap, so it runs on every platform. The rows on a real sandbox, and each failing closed when
a protection is taken out, are in tests/integration/test_containment.py. Row 4 is judged here, and on a real sandbox
by the pseudo-terminal launcher test there. Row 2's socket inventory (the designer's D-CS2-2 to D-CS2-5) is judged
here on synthetic host inventories and synthetic probe output, and the probe's own matching on synthetic mount tables.
Row 1's stand-ins on the host (``_network``) run for real on Linux, to show they leave nothing behind (register E75).
"""

from __future__ import annotations

import contextlib
import dataclasses
import errno
import json
import os
import re
import socket
import stat
import subprocess
import sys
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from aew.harness import containment as C
from aew.harness.containment import layout as L
from aew.harness.containment import probe, sockets

LAYOUT = L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=("/runs/R-1/scratch",),
                  readonly=(), hide_runs=("/runs",), hide_host=("/run",), run_exceptions=())
INVENTORY = {  # the host's side (sockets.inventory): what the table held, classified
    "control": True, "table": 40, "seconds": 0.01,
    "candidates": [{"path": "/var/lib/sss/pipes/nss", "listed": "/var/lib/sss/pipes/nss", "class": sockets.REPORTED,
                    "dev": 2050, "ino": 7, "majmin": "8:2", "fspath": "/var/lib/sss/pipes/nss"},
                   {"path": "/home/u/.cache/cm/master", "listed": "/home/u/.cache/cm/master.Xy12",
                    "class": sockets.CREDENTIAL, "dev": 2050, "ino": 8, "majmin": "8:2",
                    "fspath": "/u/.cache/cm/master"}],
    "abstract": [{"name": "@/tmp/.X11-unix/X0", "class": sockets.DISPLAY}],
    "relative": [{"name": "relative.sock", "class": sockets.REPORTED}],
    "unresolved": [{"path": "/elsewhere/ns/s.sock", "class": sockets.REPORTED}],
    "unchecked": [],
}
GOOD = {
    "host_masks": {"/run": {"type": "tmpfs", "readonly": True, "extra": []}},
    "var_run": "/run",
    "inventory": INVENTORY,
    "inside": {"reachable": [{"path": "/var/lib/sss/pipes/nss", "inside": ["/var/lib/sss/pipes/nss"]}], "errors": [],
               "seconds": 0.002},
    "display_files": {"/home/u/.Xauthority": "empty"},
    "env_set": [],
    "terminal": {"tty_nr": 0, "dev_tty": "ENXIO", "session_leader": False},
    "capabilities": {"CapInh": "0000000000000000", "CapPrm": "0000000000000000", "CapEff": "0000000000000000",
                     "CapBnd": "000001ffffffffff", "CapAmb": "0000000000000000"},
}


@pytest.fixture(autouse=True)
def no_host_facts(monkeypatch):
    monkeypatch.setattr(probe, "host_masks", lambda: ("/run",))  # whatever host runs this


def test_a_good_sandbox_passes_rows_2_to_4_with_their_facts():
    row = probe._row2(LAYOUT, GOOD)
    assert row["ok"] is True, row["reason"]
    assert row["sockets"] == [{"path": "/var/lib/sss/pipes/nss", "class": sockets.REPORTED,
                               "inside": ["/var/lib/sss/pipes/nss"]}]
    assert (row["table"], row["checked"]) == (40, 2)
    assert probe._row3(GOOD)["ok"] is True
    assert probe._row4(GOOD) == {"name": "terminal", "ok": True, "reason": None, **GOOD["terminal"]}


def test_row_2_names_every_residual_of_the_inventory_on_the_label():
    """D-CS2-3 and the review of #244: every limit of the inventory is named on the label, always, and the instances
    the table shows are listed: paths that do not resolve here (another mount namespace), relative binds (counted),
    and sockets checked at their own paths only, as no mount of their filesystem is known above any spelling."""
    row = probe._row2(LAYOUT, GOOD)
    assert row["not_covered"] == [
        "a socket bound in another network namespace",
        "a socket moved or linked into another directory",
        "a socket bound in another mount namespace at a path that names a different socket here",
        "a socket bound after the launch's check: the inventory is as of the launch",
        "a socket bound through a file descriptor's path (/proc/self/fd/<n>/...): unresolved or unchecked here",
        "a socket whose path the launcher could not check: recorded under unchecked, not failed"]
    assert row["unresolved"] == INVENTORY["unresolved"] and row["relative"] == INVENTORY["relative"]
    assert row["untranslated"] == []
    nss = {**INVENTORY["candidates"][0], "fspath": None}
    alone = [{"path": nss["path"], "class": sockets.REPORTED}]
    for real, untranslated in ((None, alone), ({"path": "/srv/nss", "fspath": None}, alone),
                               ({"path": "/srv/nss", "fspath": "/srv/nss"}, [])):
        inventory = {**INVENTORY, "candidates": [{**nss, "real": real}, INVENTORY["candidates"][1]]}
        assert probe._row2(LAYOUT, {**GOOD, "inventory": inventory})["untranslated"] == untranslated


def test_an_abstract_socket_of_a_failing_class_is_a_fact_of_the_shared_network_and_does_not_fail_the_row():
    """D-CS2-5: until CS-3 gives runs their own network namespace, an abstract socket is listed with its class under
    the shared network, and `required` claims nothing about it."""
    row = probe._row2(LAYOUT, GOOD)
    assert row["ok"] is True
    assert row["abstract"] == {"network": "shared", "sockets": [{"name": "@/tmp/.X11-unix/X0", "class": "display"}]}


@pytest.mark.parametrize(("change", "says"), [
    ({"inventory": {"error": "the socket table could not be read (FileNotFoundError: x)", "seconds": 0.0}},
     "could not be read"),
    ({"inventory": {**INVENTORY, "control": False}}, "does not list the probe's own listener"),
    ({"inside": {**GOOD["inside"], "errors": [{"path": "/home/u/x/s", "error": "EACCES"}]}}, "could not check"),
    ({"inside": {**GOOD["inside"], "reachable": [{"path": "/home/u/.cache/cm/master",
                                                   "inside": ["/home/u/.cache/cm/master", "/media/p/master"]}]}},
     "credential socket is reachable: /home/u/.cache/cm/master (inside at"),
])
def test_row_2_fails_closed_on_its_inventory(change, says):
    """D-CS2-2: a table that cannot be read, one that does not list the probe's own listener (not this namespace's), a
    check inside that errors, and a reachable socket of a failing class each fail the row."""
    row = probe._row2(LAYOUT, {**GOOD, **change})
    assert row["ok"] is False and says in row["reason"]


@pytest.mark.parametrize(("change", "says"), [
    ({"host_masks": {"/run": {"type": "ext4", "readonly": True, "extra": []}}}, "not a read-only tmpfs"),
    ({"host_masks": {"/run": {"type": "tmpfs", "readonly": False, "extra": []}}}, "not a read-only tmpfs"),
    ({"host_masks": {"/run": {"type": "tmpfs", "readonly": True, "extra": ["/run/dbus"]}}}, "did not put there"),
    ({"host_masks": {}}, "not a read-only tmpfs"),  # nothing reported: fails closed
    ({"var_run": "/srv/run"}, "outside the masked"),
])
def test_row_2_fails_closed_on_its_masks(change, says):
    row = probe._row2(LAYOUT, {**GOOD, **change})
    assert row["ok"] is False and says in row["reason"]


def test_row_2_checks_the_hosts_run_even_when_the_layout_lost_its_mask():
    """The row asks the host which trees are masked whole, not only the layout: a layout without its /run mask fails."""
    lost = L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=(), hide_host=())
    row = probe._row2(lost, {**GOOD, "host_masks": {"/run": {"type": "tmpfs", "readonly": False, "extra": ["/x"]}}})
    assert row["ok"] is False
    assert "/run is not a read-only tmpfs inside" in row["reason"] and "/run holds what" in row["reason"]


def test_row_5_fails_where_a_path_left_out_of_its_directory_is_there_inside(tmp_path):
    """CS-4 addendum 6: row 5 checks the sandbox for each path the layout leaves out of its directory, not the
    layout's word for it: one there inside fails the row, and a probe that did not report them fails it too."""
    sentinel = tmp_path / "sentinel"
    sentinel.write_bytes(b"x")
    layout = L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=(),
                      left_out=("/home/u/.netrc",), left_out_of=("/home/u",))
    seen = {"writable": {}, "left_out": []}
    assert probe._row5(layout, seen, written=(sentinel, b"x"), sibling=tmp_path / "s", name="n")["ok"] is True
    there = probe._row5(layout, {**seen, "left_out": ["/home/u/.netrc"]}, written=(sentinel, b"x"),
                        sibling=tmp_path / "s", name="n")
    assert there["ok"] is False and "/home/u/.netrc, left out of its directory, is there inside" in there["reason"]
    unreported = probe._row5(layout, {"writable": {}}, written=(sentinel, b"x"), sibling=tmp_path / "s", name="n")
    assert unreported["ok"] is False and "did not report the paths left out" in unreported["reason"]


def test_row_7_fails_where_an_independent_roles_withheld_evidence_shows_a_record_or_is_not_a_read_only_tmpfs():
    """Register F35: row 7 checks the sandbox, not the layout's word: the withheld directory must be a read-only tmpfs
    listing only the logs bound back into it; a record listed, a writable or missing mask, or no report fails it. A
    layout that withholds nothing claims nothing."""
    unit, logs = "/p/.aew/evidence/T-1", "/p/.aew/evidence/T-1/logs"
    layout = L.Layout(role="verifier", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=(logs,),
                      hide_runs=(unit,), withheld=(unit,))
    good = {"listing": ["logs"], "type": "tmpfs", "readonly": True}
    assert probe._row7(layout, {"withheld": {unit: good}})["ok"] is True
    for change, says in (({"listing": ["logs", "INV-1-impl-1.md"]}, "shows ['INV-1-impl-1.md'] inside"),
                         ({"type": "ext4"}, "is not a read-only tmpfs inside"),
                         ({"readonly": False}, "is not a read-only tmpfs inside"),
                         ({"listing": None}, "is missing inside")):
        row = probe._row7(layout, {"withheld": {unit: {**good, **change}}})
        assert row["ok"] is False and says in row["reason"], (change, row)
    assert probe._row7(layout, {})["ok"] is False
    implementer = L.Layout(role="implementer", access="write", bwrap="/usr/bin/bwrap", writable=(), readonly=())
    assert probe._row7(implementer, {}) == {"name": "independent_reads", "ok": True, "reason": None, "withheld": [],
                                            "claim": "none: the implementer's run withholds no evidence"}


def test_an_unreadable_table_is_an_error_the_row_fails_on(monkeypatch):
    def unreadable(**_kw):
        raise FileNotFoundError(2, "No such file or directory", "/proc/net/unix")

    monkeypatch.setattr(sockets, "inventory", unreadable)
    got = probe._inventory(own=(), env={})
    assert got["error"].startswith("the socket table could not be read")
    assert probe._row2(LAYOUT, {**GOOD, "inventory": got})["ok"] is False


def test_the_probes_control_listener_is_made_under_tmp_whatever_tmpdir_says(monkeypatch, tmp_path):
    """Review of #244, n4: the control listener's directory is made in the host's /tmp, which no sandbox sees (each
    has its own), even when the launching TMPDIR names a tree the read-only root shows. Synthetic: nothing is bound."""
    made: dict = {}

    def mkdtemp(**kw):
        made.update(kw)
        (tmp_path / "aew-probe-x").mkdir()
        return str(tmp_path / "aew-probe-x")

    class Listener:
        def __init__(self, *_a):
            pass

        def bind(self, path):
            made["bound"] = path

        def listen(self, _n):
            pass

        def close(self):
            pass

    isdir = probe.os.path.isdir
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(probe.tempfile, "tempdir", None)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(probe, "socket", SimpleNamespace(socket=Listener, AF_UNIX=1, SOCK_STREAM=1))
    monkeypatch.setattr(probe.tempfile, "mkdtemp", mkdtemp)
    monkeypatch.setattr(probe.os.path, "isdir", lambda p: p == "/tmp" or isdir(p))
    with probe._control() as (path, directory):
        assert (made["dir"], made["prefix"]) == ("/tmp", "aew-probe-")
        assert made["bound"] == path == os.path.join(directory, "control")


def test_a_table_that_does_not_parse_is_an_error_the_row_fails_on_never_a_crash(monkeypatch):
    """Review of #244: a record of the kernel's tables that does not parse (sockets.table, sockets.mounts) refuses the
    launch with a reason on the label; it is neither dropped nor an exception out of the self-test."""
    def unparsed(**_kw):
        raise ValueError("line 9 of /proc/net/unix is not a socket's record: b'x'")

    monkeypatch.setattr(sockets, "inventory", unparsed)
    monkeypatch.setattr(probe, "_control", lambda: contextlib.nullcontext(("/tmp/c/control", "/tmp/c")))
    got = probe._inventory(own=(), env={})
    assert got["error"] == ("the socket inventory could not parse the kernel's tables (line 9 of /proc/net/unix is "
                            "not a socket's record: b'x')")
    row = probe._row2(LAYOUT, {**GOOD, "inventory": got})
    assert row["ok"] is False and "could not parse" in row["reason"]


UNKNOWN_HOLDER = {"path": "/home/u/tools/svc.sock", "listed": "/home/u/tools/svc.sock", "class": sockets.CREDENTIAL,
                  "holder": sockets.UNIDENTIFIED, "dev": 2050, "ino": 50, "majmin": "8:2",
                  "fspath": "/u/tools/svc.sock"}
REACHED = {**GOOD, "inventory": {**INVENTORY, "candidates": [*INVENTORY["candidates"], UNKNOWN_HOLDER],
                                 "unreadable": [{"pid": 11, "name": "svc"}]},
           "inside": {**GOOD["inside"], "reachable": [{"path": UNKNOWN_HOLDER["path"],
                                                        "inside": [UNKNOWN_HOLDER["path"]]}]}}


def test_a_reachable_socket_whose_holder_cannot_be_identified_fails_row_2_naming_the_remedy():
    """The designer's D-CS2-6: a reachable listening socket of the launching user's whose holder the launcher cannot
    identify is a credential; the row fails, naming the socket and the remedy, and records the unreadable process."""
    row = probe._row2(LAYOUT, REACHED)
    assert row["ok"] is False
    assert row["reason"] == ("a credential socket is reachable: /home/u/tools/svc.sock"
                             + probe._unidentified_remedy([UNKNOWN_HOLDER["path"]], probe._host_masks(LAYOUT)))
    assert row["sockets"] == [{"path": UNKNOWN_HOLDER["path"], "class": sockets.CREDENTIAL,
                               "inside": [UNKNOWN_HOLDER["path"]], "holder": sockets.UNIDENTIFIED}]
    assert row["unreadable_processes"] == [{"pid": 11, "name": "svc"}]


def test_doctor_names_a_socket_whose_holder_cannot_be_identified_and_the_remedy(monkeypatch):
    monkeypatch.setattr(C, "supported", lambda: True)
    monkeypatch.setattr(C, "for_run", lambda **_kw: LAYOUT)
    row = probe._row2(LAYOUT, REACHED)
    monkeypatch.setattr(probe, "self_test", lambda *_a, **_kw: {"ok": False, "reason": f"row 2 (run_and_sockets): "
                                                                f"{row['reason']}", "rows": {"2": row}})
    status, detail = C.doctor({"containment": {"mode": "required"}}, "unsupported")
    assert status == "FAIL" and "/home/u/tools/svc.sock" in detail
    # The remedy claims nothing the launcher couldn't see: the holder may not be a process it can name, or stop.
    assert ("if you know what serves it, stop that or have it listen under a masked path (/run); otherwise set "
            "containment.mode: allow_weaker") in detail
    assert "stop that process" not in detail


def test_the_remedy_comes_once_names_every_such_socket_and_says_nothing_of_a_class_the_row_has_named():
    """Review of #382, m1 to m3: a display socket with no visible holder isn't told it counts as a credential, the
    remedy isn't repeated per socket, and the masked paths it offers are named."""
    display = {**UNKNOWN_HOLDER, "path": "/s/.X11-unix/X0", "listed": "/s/.X11-unix/X0", "class": sockets.DISPLAY,
               "ino": 51}
    inventory, inside = REACHED["inventory"], REACHED["inside"]
    seen = {**REACHED, "inventory": {**inventory, "candidates": [*inventory["candidates"], display]},
            "inside": {**inside, "reachable": [*inside["reachable"],
                                               {"path": display["path"], "inside": [display["path"]]}]}}
    reason = probe._row2(LAYOUT, seen)["reason"]
    assert reason.count("no process AEW can read") == 1, reason
    assert reason.startswith(f"a credential socket is reachable: {UNKNOWN_HOLDER['path']}; "
                             f"a display socket is reachable: {display['path']} (the launching user owns "
                             f"{UNKNOWN_HOLDER['path']}, {display['path']} and"), reason
    assert "under a masked path (/run)" in reason, reason
    assert "credential:" not in reason and "counts as" not in reason, reason


@pytest.mark.parametrize("known_first", [True, False], ids=["unidentified_last", "unidentified_first"])
def test_the_remedy_names_the_socket_it_is_about_whichever_comes_last(known_first):
    """Review of the follow-ons, m1: with a second failing socket whose holder is known, the remedy lands on whichever
    is last, so a bare "it" could mean the wrong one."""
    known = {**UNKNOWN_HOLDER, "path": "/s/tools/agent.sock", "listed": "/s/tools/agent.sock", "ino": 51}
    del known["holder"]
    inventory, inside = REACHED["inventory"], REACHED["inside"]
    both = {"path": known["path"], "inside": [known["path"]]}
    seen = {**REACHED, "inventory": {**inventory, "candidates": [*inventory["candidates"], known]},
            "inside": {**inside, "reachable": [both, *inside["reachable"]] if known_first
                       else [*inside["reachable"], both]}}
    reason = probe._row2(LAYOUT, seen)["reason"]
    assert f"the launching user owns {UNKNOWN_HOLDER['path']} and no process" in reason, reason
    assert f"owns {known['path']}" not in reason, reason


def test_the_remedy_offers_every_mask_row_2_checks_but_a_system_services_own_directory(monkeypatch):
    """Review of the follow-ons, m2 and m4. It speaks of the layout's masks as well as the host's, the ones row 2 finds
    masked, and offers neither the GSS-API proxy's directory nor WSLg's as a place to listen. Row 2 still checks both.
    """
    monkeypatch.setattr(probe, "host_masks", lambda: (L.RUN, L.GSSPROXY, L.WSLG))
    layout = dataclasses.replace(LAYOUT, hide_host=(L.RUN, "/layout/own"))
    reason = probe._row2(layout, REACHED)["reason"]
    assert "have it listen under a masked path (/run, /layout/own);" in reason, reason
    assert f"{L.GSSPROXY} is not a read-only tmpfs" in reason and f"{L.WSLG} is not a read-only tmpfs" in reason, reason


def test_establish_makes_the_self_tests_sentinel_before_the_layout_lists_its_directory(tmp_path, monkeypatch):
    """Quick check 4 of #283, m12: a workspace directly under the home has the home for its parent, a directory a
    secret is left out of. The sentinel next to the workspace is made before the layout lists that directory, so the
    layout puts it back and row 5's append meets it; it is gone after the launch."""
    ws = tmp_path / "ws"
    ws.mkdir()
    seen: dict[str, Any] = {}

    def planned(**_kw: Any) -> L.Layout:
        seen["at_layout"] = sorted(p.name for p in tmp_path.glob(".aew-containment-probe-*.sentinel"))
        return LAYOUT

    def tested(_layout: L.Layout, **kw: Any) -> dict[str, Any]:
        seen["sentinel"] = kw["sentinel"]
        return {"ok": True, "reason": None, "rows": {}}

    monkeypatch.setattr(C, "supported", lambda: True)
    monkeypatch.setattr(C, "for_run", planned)
    monkeypatch.setattr(probe, "self_test", tested)
    monkeypatch.setattr(probe, "mechanism", lambda _layout: "bubblewrap 0.4.0")
    layout, _ = C.establish(role="reviewer", scope="ticket", workspace=str(ws), run_dir=tmp_path / "run",
                            scratch=str(tmp_path / "run" / "s"), bridge_dir=None,
                            policy={"containment": {"network": {"mode": "shared"}}}, project=str(tmp_path), env={})
    assert layout is LAYOUT and seen["sentinel"].parent == tmp_path
    assert seen["at_layout"] == [seen["sentinel"].name] and not seen["sentinel"].exists()


def test_row_2_records_what_the_host_could_not_check():
    """A socket path the launcher could not check (an error other than its absence) is on the label, with its class
    and why, and so is each of the launching user's processes it could not read (review of #244)."""
    unchecked = [{"path": "/home/other/private/s.sock", "class": sockets.REPORTED, "error": "Permission denied"}]
    row = probe._row2(LAYOUT, {**GOOD, "inventory": {**INVENTORY, "unchecked": unchecked}})
    assert row["unchecked"] == unchecked
    unreadable = [{"pid": 11, "name": "svc"}]  # the launching user's, not readable in /proc
    row = probe._row2(LAYOUT, {**GOOD, "inventory": {**INVENTORY, "unreadable": unreadable}})
    assert row["unreadable_processes"] == unreadable and row["ok"] is True


# ----------------------------------------------------------------------------------------- the probe's matching
def payload() -> dict:
    """The probe's definitions, without running it (its main part runs only as ``__main__``)."""
    namespace: dict = {"__name__": "aew_probe_payload"}
    exec(probe._PAYLOAD, namespace)  # noqa: S102 (the module's own constant, read for its functions)
    return namespace


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the comm and /proc are Linux's")
def test_the_probe_reads_its_capabilities_whatever_bytes_its_comm_holds():
    """``/proc/self/status`` names the process by its comm, which can be any bytes; the probe's capability row still
    reads the Cap* masks when the comm is not UTF-8 and holds a carriage return."""
    child = ("import ctypes, json, sys; ctypes.CDLL(None).prctl(15, b'\\xff\\rCapEff:\\tff', 0, 0, 0); "
             "ns = {'__name__': 'aew_probe_payload'}; exec(sys.stdin.read(), ns); "
             "print(json.dumps(ns['capabilities']()))")
    out = subprocess.run([sys.executable, "-I", "-c", child], input=probe._PAYLOAD, capture_output=True, text=True,
                         timeout=60, check=False)
    assert out.returncode == 0, out.stderr
    caps = json.loads(out.stdout)
    assert set(caps) == {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"}, caps
    assert all(re.fullmatch(r"[0-9a-f]{16}", mask) for mask in caps.values()), caps


MOUNTS = [("8:1", "/", "/", "xfs", True), ("8:2", "/", "/home", "xfs", True),
          ("8:2", "/u/proj", "/run/media/p", "xfs", True), ("0:50", "/", "/run", "tmpfs", True)]


def test_the_probe_looks_for_a_socket_at_every_mount_of_its_filesystem_that_holds_it():
    """D-CS2-2: the same file may be at more than one path inside (a bind of it, or of a parent)."""
    inside_paths = payload()["inside_paths"]
    socket = {"path": "/home/u/proj/s", "majmin": "8:2", "fspath": "/u/proj/s"}
    assert inside_paths(socket, MOUNTS) == ["/home/u/proj/s", "/run/media/p/s"]
    assert inside_paths({**socket, "fspath": None}, MOUNTS) == ["/home/u/proj/s"]  # no mount of it known: its own path
    assert inside_paths({**socket, "majmin": "8:9"}, MOUNTS) == ["/home/u/proj/s"]  # another filesystem's mounts


def test_the_probe_checks_a_socket_at_its_resolved_spelling_too():
    """Review of #244: a socket is also looked for at the path its directory resolves to on the host, and at that
    spelling's place under every mount of its filesystem."""
    ns = payload()
    linked = {"path": "/srv/link/s", "dev": 2050, "ino": 9, "majmin": "8:2", "fspath": None,
              "real": {"path": "/home/u/proj/s", "fspath": "/u/proj/s"}}
    assert ns["inside_paths"](linked, MOUNTS) == ["/srv/link/s", "/home/u/proj/s", "/run/media/p/s"]

    def lstat(path):
        if path != "/home/u/proj/s":
            raise FileNotFoundError(2, "absent", path)
        return SimpleNamespace(st_mode=stat.S_IFSOCK | 0o755, st_dev=2050, st_ino=9)

    ns["os"] = SimpleNamespace(lstat=lstat)
    assert ns["reachable"]([linked], MOUNTS) == ([{"path": "/srv/link/s", "inside": ["/home/u/proj/s"]}], [])
    assert ns["reachable"]([{**linked, "real": None}], MOUNTS) == ([], [])


def test_the_probe_counts_a_socket_reachable_only_when_the_same_file_is_there():
    """Reachable means the same socket file, by device and inode, at a path inside: a same-named socket of the
    sandbox's own, or a mask in its place, does not count; a check that errors is reported, not passed."""
    ns = payload()
    files = {"/home/u/proj/s": (2050, 9), "/run/media/p/s": (2050, 9), "/home/u/other/s": (2050, 77)}
    errors = {"/home/u/locked/s": errno.EACCES}

    def lstat(path):
        if path in errors:
            raise PermissionError(errors[path], "denied", path)
        if path not in files:
            raise FileNotFoundError(2, "absent", path)
        return SimpleNamespace(st_mode=stat.S_IFSOCK | 0o755, st_dev=files[path][0], st_ino=files[path][1])

    ns["os"] = SimpleNamespace(lstat=lstat)
    found, failed = ns["reachable"]([
        {"path": "/home/u/proj/s", "dev": 2050, "ino": 9, "majmin": "8:2", "fspath": "/u/proj/s"},
        {"path": "/home/u/other/s", "dev": 2050, "ino": 10, "majmin": "8:2", "fspath": None},   # another file there
        {"path": "/run/user/1000/bus", "dev": 26, "ino": 5, "majmin": "0:26", "fspath": "/bus"},  # under a mask
        {"path": "/home/u/locked/s", "dev": 2050, "ino": 11, "majmin": "8:2", "fspath": None},
    ], MOUNTS)
    assert found == [{"path": "/home/u/proj/s", "inside": ["/home/u/proj/s", "/run/media/p/s"]}]
    assert failed == [{"path": "/home/u/locked/s", "error": "EACCES"}]


@pytest.mark.parametrize("byte", [b"\r", b"\x0b", b"\x0c"])
def test_the_probe_reads_its_mount_table_as_the_kernel_writes_it(tmp_path, byte):
    """Review of #244: inside, as on the host (sockets.mounts), fields are split at single spaces only and unescaped,
    and a line that does not parse raises, which the row fails on (`inside.errors`)."""
    mountinfo = payload()["mountinfo"]
    path = tmp_path / "mountinfo"
    path.write_bytes(b"22 1 8:1 / / ro,relatime shared:1 - xfs /dev/sda1 rw\n"
                     b"23 22 8:2 /u/p\\040q /media/p" + byte + b"t rw - xfs /dev/sda2 rw\n"
                     b"24 22 0:50 / /run ro,nosuid - tmpfs tmpfs ro\n")
    assert mountinfo(str(path)) == [("8:1", "/", "/", "xfs", True),
                                    ("8:2", "/u/p q", "/media/p" + byte.decode() + "t", "xfs", False),
                                    ("0:50", "/", "/run", "tmpfs", True)]
    path.write_bytes(b"22 1 8:1 / / ro - xfs /dev/sda1 rw\n23 22 8:2 /u/p /media/p\n")
    with pytest.raises(ValueError, match="is not a mount's"):
        mountinfo(str(path))


def test_a_mount_table_the_probe_cannot_read_or_parse_is_an_error_row_2_fails_on(tmp_path):
    mount_table = payload()["mount_table"]
    path = tmp_path / "mountinfo"
    path.write_bytes(b"22 1 8:1 / / ro - xfs /dev/sda1 rw\n")
    assert mount_table(str(path)) == ([("8:1", "/", "/", "xfs", True)], [])
    path.write_bytes(b"22 1 8:1 / / ro xfs /dev/sda1 rw\n")
    table, errors = mount_table(str(path))
    assert table == [] and [e["path"] for e in errors] == [str(path)] and "is not a mount's" in errors[0]["error"]
    assert mount_table(str(tmp_path / "absent"))[1][0]["path"] == str(tmp_path / "absent")
    row = probe._row2(LAYOUT, {**GOOD, "inside": {**GOOD["inside"], "errors": errors}})
    assert row["ok"] is False and f"could not check {path} inside" in row["reason"]


def test_the_probe_is_handed_each_spelling_of_each_socket():
    linked = {**INVENTORY["candidates"][1], "real": {"path": "/srv/cm/master", "fspath": "/srv/cm/master"}}
    assert probe._candidates({**INVENTORY, "candidates": [INVENTORY["candidates"][0], linked]}) == [
        {"path": "/var/lib/sss/pipes/nss", "dev": 2050, "ino": 7, "majmin": "8:2", "fspath": "/var/lib/sss/pipes/nss",
         "real": None},
        {"path": "/home/u/.cache/cm/master", "dev": 2050, "ino": 8, "majmin": "8:2", "fspath": "/u/.cache/cm/master",
         "real": {"path": "/srv/cm/master", "fspath": "/srv/cm/master"}}]


@pytest.mark.skipif(sys.platform == "win32", reason="the probe runs in a Linux sandbox: its paths are POSIX, and a "
                                                    "symlink needs a privilege on Windows")
def test_the_probe_finds_in_a_masked_tree_exactly_what_the_layout_did_not_put_there(tmp_path):
    """Review of #244, m2: row 2's "holding only what the layout put there" rests on the probe's listing of each mask.
    In a synthetic tree, the paths the layout put there and the directories on the way to them are not listed, nor is
    anything under them; any other entry is, a link included, and a link on the way to an allowed path too (review of
    #244, n3)."""
    masked_tree = payload()["masked_tree"]
    root = tmp_path / "run"
    allowed = root / "media" / "u" / "d" / "proj"
    (allowed / "inside").mkdir(parents=True)
    (root / "media" / "u" / "other").write_text("x")
    (root / "media" / "u" / "d" / ".hidden").mkdir()
    (root / "lnk").symlink_to(root / "media")
    (tmp_path / "elsewhere" / "proj").mkdir(parents=True)
    (root / "via").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    beyond = root / "via" / "proj"  # allowed, but reached through a link
    assert sorted(masked_tree(str(root), {str(allowed), str(beyond)})) == sorted(
        str(p) for p in (root / "media" / "u" / "other", root / "media" / "u" / "d" / ".hidden", root / "lnk",
                         root / "via"))
    assert masked_tree(str(root), {str(allowed), str(beyond), str(root / "via"), str(root / "media" / "u" / "other"),
                                   str(root / "media" / "u" / "d" / ".hidden"), str(root / "lnk")}) == []


# --------------------------------------------------------------------------------------------- aew doctor
@pytest.mark.parametrize(("abstract", "status"), [
    ([{"name": "@/tmp/.X11-unix/X0", "class": "display"}, {"name": "@/tmp/dbus-1", "class": "credential"},
      {"name": "@/tmp/.ICE-unix/1", "class": "reported"}], "WARN"),
    ([{"name": "@ISCSIADM_ABSTRACT_NAMESPACE", "class": "reported"}], "PASS"),
])
def test_doctor_warns_of_each_failing_class_of_abstract_socket_on_the_shared_network(monkeypatch, abstract, status):
    """D-CS2-5: on the host's network (containment.network.mode: shared), a passing sandbox with an abstract socket of
    a failing class is a WARN naming its class and that the default network mode closes it; a reported one is not."""
    monkeypatch.setattr(C, "supported", lambda: True)
    monkeypatch.setattr(C, "for_run", lambda **_kw: LAYOUT)
    monkeypatch.setattr(probe, "self_test", lambda *_a, **_kw: {"ok": True, "reason": None, "rows": {
        "2": {"abstract": {"network": "shared", "sockets": abstract}}}})
    monkeypatch.setattr(probe, "mechanism", lambda _layout: "bubblewrap 0.4.0")
    got, detail = C.doctor({"containment": {"network": {"mode": "shared"}}}, "unsupported")
    assert got == status
    if status == "WARN":
        assert detail.endswith("; abstract credential socket on the shared network; the default network mode "
                               "(proxy_only) closes it; abstract display socket on the shared network; the default "
                               "network mode (proxy_only) closes it")


@pytest.mark.parametrize("ok", [True, False], ids=["passed", "self_test_failed"])
def test_doctors_containment_line_records_what_its_sandbox_found_and_is_the_only_line(monkeypatch, ok):
    """The designer's RG-1, as CAP-1 PR 2 has it: one sandbox, the containment line's, also runs the register's health
    checks, whose results go to the register, for the capability lines; RG-1's own `ripgrep` line is gone. A self-test
    that failed still reports what it read: a provider's check is no part of that verdict."""
    from aew.capability import ops

    tools = {"ripgrep": {"tried": []}}
    recorded: list[Any] = []
    monkeypatch.setattr(ops, "record_contained", recorded.append)
    monkeypatch.setattr(C, "supported", lambda: True)
    monkeypatch.setattr(C, "for_run", lambda **_kw: LAYOUT)
    monkeypatch.setattr(probe, "self_test", lambda *_a, **_kw: {
        "ok": ok, "reason": None if ok else "row 3 (terminal): failed", "tools": tools,
        "rows": {"2": {"abstract": {"network": "shared", "sockets": []}}}})
    monkeypatch.setattr(probe, "mechanism", lambda _layout: "bubblewrap 0.4.0")
    policy = {"containment": {"mode": "allow_weaker", "network": {"mode": "shared"}}}
    got = C.doctor_checks(policy, "unsupported")
    assert [name for name, _, _ in got] == ["containment"] and recorded == [tools]
    assert C.doctor(policy, "unsupported") == got[0][1:]


@pytest.mark.parametrize(("change", "says"), [
    ({"terminal": {"tty_nr": 34816, "dev_tty": "opened", "session_leader": True}}, "controlling terminal"),
    ({"terminal": {"tty_nr": 0, "dev_tty": "opened", "session_leader": False}}, "controlling terminal"),
    ({"terminal": {"tty_nr": 34816, "dev_tty": "ENXIO", "session_leader": False}}, "controlling terminal"),
    ({"terminal": {}}, "controlling terminal"),  # nothing reported: fails closed
])
def test_row_4_fails_closed_on_a_controlling_terminal(change, says):
    row = probe._row4({**GOOD, **change})
    assert row["ok"] is False and says in row["reason"]


def test_row_4_records_whether_the_process_leads_its_session_and_does_not_require_it():
    """Under --new-session bubblewrap's own process in the sandbox leads the session (seen on CI): what the kernel's
    TIOCSTI check reads is the controlling terminal, which the process has none of."""
    row = probe._row4({**GOOD, "terminal": {"tty_nr": 0, "dev_tty": "ENXIO", "session_leader": False}})
    assert row["ok"] is True and row["session_leader"] is False


def test_row_8_passes_a_process_with_every_capability_set_empty_and_records_its_bounding_set():
    row = probe._row8(GOOD)
    assert row["ok"] is True and row["name"] == "capabilities" and row["capabilities"] == GOOD["capabilities"]


@pytest.mark.parametrize(("name", "says"), [
    ("CapEff", "holds capabilities (CapEff"), ("CapPrm", "holds capabilities (CapPrm"),
    ("CapInh", "holds capabilities (CapInh"), ("CapAmb", "holds capabilities (CapAmb"),
])
def test_a_contained_process_that_holds_any_capability_never_passes_row_8(name, says):
    caps = {**GOOD["capabilities"], name: "000001fffeffffff"}
    row = probe._row8({**GOOD, "capabilities": caps})
    assert row["ok"] is False and says in row["reason"]


@pytest.mark.parametrize("caps", [None, {}, {"CapEff": "0000000000000000"},
                                  {**GOOD["capabilities"], "CapEff": "not-hex"}])
def test_row_8_fails_closed_on_capability_sets_the_probe_could_not_read(caps):
    assert probe._row8({**GOOD, "capabilities": caps})["ok"] is False


def test_the_probe_reads_its_own_capability_sets(tmp_path):
    space = payload()
    status = tmp_path / "status"
    status.write_text("Name:\tsh\nCapInh:\t0000000000000000\nCapPrm:\t0000000000000000\n"
                      "CapEff:\t0000000000000000\nCapBnd:\t000001ffffffffff\nCapAmb:\t0000000000000000\n")
    real_open = open
    space["open"] = lambda p, *a, **k: real_open(status if p == "/proc/self/status" else p, *a, **k)
    assert space["capabilities"]() == GOOD["capabilities"]


@pytest.mark.parametrize(("change", "says"), [
    ({"display_files": {"/home/u/.Xauthority": "readable"}}, "is readable"),
    ({"env_set": ["DISPLAY"]}, "DISPLAY reaches"),
])
def test_row_3_fails_closed(change, says):
    row = probe._row3({**GOOD, **change})
    assert row["ok"] is False and says in row["reason"]


# ------------------------------------------------------------------------------- row 1: the run's own network (CS-3b)
NET = {"relay": True, "egress": True, "abstract": "aew-probe-0011", "token": "t0k", "secret": "s3c",
       "seen": ["Bearer s3c"], "server": "echoed", "inside": {"bridge": "/tmp/aew-bridge-x/b.sock"}}
INSIDE = {"netns": "net:[4026532900]", "direct": "ENETUNREACH", "direct_udp": "ENETUNREACH",
          "direct6": "ENETUNREACH", "host_port": "ECONNREFUSED", "host_abstract": "ECONNREFUSED", "abstract": [],
          "listening": [["tcp", 4100], ["tcp", 4101], ["tcp", 4102]], "server": "echoed",
          "relay": {"status": "HTTP/1.1 200 OK", "body": "t0k"}, "egress": {"status": "HTTP/1.1 403 Forbidden"},
          "bridge": "connected"}
PRIVATE = L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=(),
                   network=L.PROXY_ONLY, net_dir="/tmp/aew-net-x")


def row1(monkeypatch, inside=None, **net):
    monkeypatch.setattr(probe, "_netns", lambda pid="self": "net:[4026531840]")  # the launcher's, and PID 1's
    return probe._row1(PRIVATE, {"network": INSIDE if inside is None else inside}, {**NET, **net})


def test_row_1_passes_on_a_network_of_the_runs_own_and_records_what_it_checked(monkeypatch):
    row = row1(monkeypatch, egress_checked={"egress_allow": ["models.opencode.ai:443"]})
    assert row["ok"] is True and row["mode"] == L.PROXY_ONLY
    assert row["egress_allow"] == ["models.opencode.ai:443"]  # the allowlist it checked (register E143)
    # a policy with no list (the contained Lead's) is named, as the label names it (#339 review n4)
    lead = row1(monkeypatch, egress_checked={"egress_policy": "any_public"})
    assert lead["egress_policy"] == "any_public" and "egress_allow" not in lead
    assert row["netns"] == {"inside": "net:[4026532900]", "launcher": "net:[4026531840]"}
    assert row["checks"]["host_abstract"] == "ECONNREFUSED" and row["listening"] == INSIDE["listening"]


@pytest.mark.parametrize(("change", "says"), [
    ({"netns": "net:[4026531840]"}, "is the host's"),
    ({"netns": None}, "is the host's"),
    ({"direct": "connected"}, "direct TCP connection"),
    ({"direct_udp": "sent"}, "direct UDP connection"),
    ({"direct6": "connected"}, "direct IPv6 TCP connection"),
    # a socket the probe could not create is recorded by its errno name; only EAFNOSUPPORT on direct6 is "no route"
    ({"direct6": "EMFILE"}, "direct IPv6 TCP connection"),
    ({"direct": "EPERM"}, "direct TCP connection"),
    ({"direct_udp": "ENOBUFS"}, "direct UDP connection"),
    ({"host_port": "connected"}, "a loopback port the host holds is reachable inside"),
    ({"host_abstract": "connected"}, "an abstract socket the host holds is reachable inside"),
    ({"abstract": ["@aew-probe-0011"]}, "an abstract socket the host holds is reachable inside"),
    ({"listening": [["tcp", 4100], ["tcp", 8080]]}, "ports listen inside beyond the shim's"),
    ({"listening": [["tcp", 4100], ["udp", 5353]]}, "ports listen inside beyond the shim's"),
    ({"relay": {"status": "HTTP/1.1 502 Bad Gateway", "body": ""}}, "did not reach its upstream"),
    ({"egress": {"status": "HTTP/1.1 200 Connection Established"}}, "did not refuse aew-probe.invalid:443"),
    ({"bridge": "ENOENT"}, "the bridge does not answer inside"),
])
def test_row_1_fails_closed_on_each_protection_taken_out(monkeypatch, change, says):
    row = row1(monkeypatch, {**INSIDE, **change})
    assert row["ok"] is False and says in row["reason"], row["reason"]


def test_row_1_fails_when_the_relay_did_not_swap_the_sentinel_or_the_supervisor_cannot_reach_the_server(monkeypatch):
    assert "did not put the credential in place" in row1(monkeypatch, seen=["Bearer aew-relay-x"])["reason"]
    assert "could not reach the sandbox's loopback" in row1(monkeypatch, server="no_answer")["reason"]
    assert row1(monkeypatch, {})["reason"] == "the probe did not report its network"


def test_row_1_on_a_network_without_routes_fails_on_any_route_that_answers(monkeypatch):
    quiet = {**INSIDE, "listening": [["tcp", 4100]], "relay": {"error": "ECONNREFUSED"},
             "egress": {"error": "ECONNREFUSED"}}
    assert row1(monkeypatch, quiet, relay=False, egress=False)["ok"] is True
    assert "a provider route answers" in row1(monkeypatch, {**quiet, "relay": INSIDE["relay"]}, relay=False,
                                              egress=False)["reason"]


@pytest.mark.skipif(sys.platform != "linux", reason="the probe runs in a Linux sandbox: an error's name is Linux's "
                                                    "(Windows names it WSAEAFNOSUPPORT)")
def test_a_host_without_ipv6_records_no_ipv6_route_and_still_passes_row_1(monkeypatch):
    """A kernel without IPv6 refuses the socket itself, whatever ``socket.has_ipv6`` says: the probe records that as
    the route's answer and the judge accepts it, rather than the probe failing and every launch with a network of its
    own being refused (register E362). Any other family still gets its socket."""
    real = socket.socket

    def no_ipv6(family=socket.AF_INET, *args, **kwargs):
        if family == socket.AF_INET6:
            raise OSError(errno.EAFNOSUPPORT, os.strerror(errno.EAFNOSUPPORT))
        return real(family, *args, **kwargs)

    attempt = payload()["attempt"]
    monkeypatch.setattr(socket, "socket", no_ipv6)
    direct6 = attempt(socket.AF_INET6, (probe.OUTSIDE6, 9))
    assert direct6 == "EAFNOSUPPORT"
    assert attempt(socket.AF_UNIX, "\0aew-probe-e362-unbound") == "ECONNREFUSED"  # other families: as before
    assert row1(monkeypatch, {**INSIDE, "direct6": direct6})["ok"] is True


def test_row_1_on_the_hosts_network_claims_nothing():
    row = probe._row1(L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=()), {},
                      None)
    assert row == {"name": "network", "ok": True, "reason": None, "mode": "shared",
                   "claim": "none: the run shares the host's network"}


def socket_inodes() -> set[int]:
    """The inode of every socket this process holds a descriptor for."""
    held = set()
    for fd in os.listdir("/proc/self/fd"):
        with contextlib.suppress(OSError):
            target = os.readlink(f"/proc/self/fd/{fd}")
            if target.startswith("socket:["):
                held.add(int(target[len("socket:["):-1]))
    return held


def tcp_listening() -> set[int]:
    """The inode of every TCP socket in ``LISTEN`` (state ``0A``) in this network namespace, whoever holds it. A
    socket the kernel keeps for a thread blocked in ``accept`` is listed here after its descriptor is closed."""
    found = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        with contextlib.suppress(FileNotFoundError), open(table, encoding="ascii") as f:
            found |= {int(row[9]) for row in (line.split() for line in f.readlines()[1:]) if row[3] == "0A"}
    return found


def unix_names() -> set[str]:
    """Every bound Unix socket's name in this network namespace, an abstract one as ``@name``."""
    with open("/proc/net/unix", encoding="utf-8", errors="replace") as f:
        return {row[7] for row in (line.split() for line in f.readlines()[1:]) if len(row) > 7}


def relayed(path: str, sentinel: str) -> bytes:
    """One request through the probe's relay, as the probe makes it inside: what came back."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:  # pyright: ignore[reportAttributeAccessIssue]
        s.settimeout(10)
        s.connect(path)
        s.sendall(f"GET /aew-probe/check HTTP/1.1\r\nHost: probe\r\nAuthorization: Bearer {sentinel}\r\n\r\n".encode())
        out = b""
        while chunk := s.recv(4096):
            out += chunk
    return out


@pytest.mark.skipif(sys.platform != "linux", reason="row 1's stand-ins exist only on Linux: _network yields None on "
                                                    "win32")
def test_the_probes_network_stand_ins_leave_no_listener_socket_or_thread_behind(tmp_path):
    """Register E75: the upstream's port stayed in ``LISTEN`` after every run, its thread blocked in ``accept``, and
    answered any local connection with the token (the dashboard tests' 32-byte replies on CI). Each of ``_network``'s
    own sockets is found by its inode while it is open, so nothing another process does can pass or fail this. After
    exit each is gone, closed or collected: a socket nothing closes is collected when ``_network``'s frame ends, so
    this fails only when something keeps one alive, as the upstream's blocked ``accept`` did, and not for a dropped
    ``close()`` alone (review of #271, m1; a ``ResourceWarning`` check is E75's follow-on)."""
    before, threads = socket_inodes(), set(threading.enumerate())
    with probe._network(dataclasses.replace(PRIVATE, net_dir=str(tmp_path)), egress_policy=None, bridge=None) as net:
        assert net is not None
        listeners = (socket_inodes() - before) & tcp_listening()
        answer = relayed(str(tmp_path / probe.PROBE_RELAY), net["inside"]["sentinel"])
        assert answer.endswith(net["token"].encode()) and net["seen"] == [f"Bearer {net['secret']}"], answer
        assert f"@{net['abstract']}" in unix_names()
    assert len(listeners) == 2, listeners  # the upstream and the port the host holds
    assert listeners & tcp_listening() == set()
    assert f"@{net['abstract']}" not in unix_names()
    assert [t.name for t in threading.enumerate() if t not in threads] == []


def test_row_2_on_a_network_of_the_runs_own_fails_on_a_host_abstract_socket_listed_inside_and_ignores_row_1s_own():
    held = [{"name": "@/tmp/.X11-unix/X0", "class": sockets.DISPLAY}, {"name": "@aew-probe-0011", "class": "reported"}]
    seen = {**GOOD, "inventory": {**INVENTORY, "abstract": held}, "network": {"abstract": ["@/tmp/.X11-unix/X0"]}}
    row = probe._row2(PRIVATE, seen, NET)
    assert row["ok"] is False and "an abstract display socket the host holds is listed inside" in row["reason"]
    assert row["abstract"]["sockets"] == held[:1] and row["abstract"]["visible_inside"] == held[:1]
    assert probe._row2(PRIVATE, {**seen, "network": {"abstract": []}}, NET)["abstract"]["visible_inside"] == []


# ------------------------------------------------------------------------- row 1 under the Lead's any-public (CS-4)
def test_row_1s_planted_egress_target_is_off_the_allowlist_or_under_any_public_the_hosts_own_port():
    """CS-4: the Lead's egress admits any public address and has no allowlist, so row 1 plants a host address
    instead, which R-6 refuses before connecting; the workers' allowlist keeps its unlisted name."""
    from aew.harness.containment import egress

    assert probe.planted_egress(egress.AnyPublic(), 40123) == ("127.0.0.1:40123", "a host address (R-6)")
    assert probe.planted_egress(egress.Allowlist(["models.opencode.ai:443"]), 40123) == (probe.UNLISTED,
                                                                                        "on no allowlist")
    assert probe.planted_egress(None, 40123) == (probe.UNLISTED, "on no allowlist")


def test_row_1_under_any_public_names_the_host_address_the_proxy_did_not_refuse(monkeypatch):
    planted = {"planted": "127.0.0.1:40123", "planted_why": "a host address (R-6)"}
    assert row1(monkeypatch, **planted)["ok"] is True
    assert row1(monkeypatch, **planted)["egress_refused"] == {"target": "127.0.0.1:40123",
                                                              "why": "a host address (R-6)"}
    row = row1(monkeypatch, {**INSIDE, "egress": {"status": "HTTP/1.1 200 Connection Established"}}, **planted)
    assert row["ok"] is False and "did not refuse 127.0.0.1:40123, which is a host address (R-6)" in row["reason"]


# ------------------------------------------------------------------- row 4, the Lead's relayed terminal (CS-4, R-7)
RELAYED = {"expect": [136, 7], "forbid": [136, 1]}
ON_RELAY = {"tty_nr": probe.tty_nr(136, 7), "dev_tty": "opened", "session_leader": True, "tty_fds": {"0": [136, 7]}}


def test_the_tty_nr_encoding_is_the_kernels():
    assert probe.tty_nr(136, 2) == 34818  # measured on the Rocky VM (4.18): /dev/pts/2
    assert probe.tty_nr(4, 1) == 1025
    assert probe.tty_nr(136, 300) == (300 & 0xFF) | (136 << 8) | ((300 & ~0xFF) << 12)


def test_row_4_for_the_lead_passes_when_its_controlling_terminal_is_the_relays_and_no_other_is_open():
    row = probe._row4({**GOOD, "terminal": ON_RELAY}, RELAYED)
    assert row["ok"] is True and row["relayed"] is True and row["expect"] == [136, 7]


@pytest.mark.parametrize(("terminal", "says"), [
    ({**ON_RELAY, "tty_nr": 0, "dev_tty": "ENXIO"}, "is not the relay's pseudo-terminal"),
    ({**ON_RELAY, "tty_nr": probe.tty_nr(136, 1)}, "is not the relay's pseudo-terminal"),
    ({**ON_RELAY, "dev_tty": "ENXIO"}, "is not the relay's pseudo-terminal"),
    ({**ON_RELAY, "tty_fds": {"0": [136, 7], "5": [136, 1]}}, "the launching terminal [136, 1] is open inside"),
    ({**ON_RELAY, "tty_fds": {"0": [136, 7], "3": [4, 2]}}, "a terminal other than the relay's is open inside"),
    ({k: v for k, v in ON_RELAY.items() if k != "tty_fds"}, "did not list its open terminals"),
    ({}, "is not the relay's pseudo-terminal"),  # nothing reported: fails closed
])
def test_row_4_for_the_lead_fails_closed(terminal, says):
    row = probe._row4({**GOOD, "terminal": terminal}, RELAYED)
    assert row["ok"] is False and says in row["reason"], row["reason"]


def test_a_workers_row_4_still_requires_no_controlling_terminal_at_all():
    assert probe._row4({**GOOD, "terminal": ON_RELAY})["ok"] is False  # the Lead's shape is a failure for a worker


# --------------------------------------------------------------------------- row 6, the store's path (CS-4, CB-07)
STORE = "/p/.aew/state"
LEAD_STORES = [{"store": STORE, "below": ["/p/.aew"]}]
SHIELDED = [{"store": STORE, "cover": "/p/.aew", "readonly": True,
             "below": {"/p/.aew": {"mount_point": True, "readonly": True}}}]


def test_the_probe_reads_the_store_paths_shield_from_its_mount_table():
    """The Lead's tree: the project writable, `.aew` re-bound read-only after it; the masks under `.aew/local` do not
    cover the store. Read, never renamed."""
    shield = payload()["shield"]
    table = [("8:1", "/", "/", "xfs", True), ("8:1", "/p", "/p", "xfs", True), ("8:1", "/p", "/p", "xfs", False),
             ("8:1", "/p/.aew", "/p/.aew", "xfs", True), ("0:60", "/", "/p/.aew/local", "tmpfs", True)]
    assert shield(LEAD_STORES, table) == SHIELDED
    assert shield(LEAD_STORES, table[:3]) == [{"store": STORE, "cover": "/p", "readonly": False,
                                                "below": {"/p/.aew": {"mount_point": False, "readonly": False}}}]
    assert payload()["covering"]("/q/x", table) == ("/", True)


def test_row_6_passes_on_a_shielded_store_and_claims_nothing_without_one():
    assert probe._row6({"store_shield": SHIELDED}, LEAD_STORES)["ok"] is True
    worker = [{"store": STORE, "below": []}]
    assert probe._row6({"store_shield": [{"store": STORE, "cover": "/p", "readonly": True, "below": {}}]},
                       worker)["ok"] is True
    assert probe._row6({}, []) == {"name": "store_path", "ok": True, "reason": None, "stores": [],
                                   "claim": "none: the layout's project has no store"}


@pytest.mark.parametrize(("shield", "says"), [
    ([{**SHIELDED[0], "readonly": False, "cover": "/p"}], "is on a writable mount inside (/p)"),
    ([{**SHIELDED[0], "below": {"/p/.aew": {"mount_point": False, "readonly": False}}}], "is not a mount point"),
    ([{**SHIELDED[0], "below": {"/p/.aew": {"mount_point": True, "readonly": False}}}], "is not read-only inside"),
    (None, "did not report the mounts on the store's path"),  # missing: fails closed
    ([], "did not report the mounts on the store's path"),
])
def test_row_6_fails_closed(shield, says):
    row = probe._row6({"store_shield": shield} if shield is not None else {}, LEAD_STORES)
    assert row["ok"] is False and says in row["reason"], row["reason"]


def test_row_6s_paths_are_each_spelling_of_the_store_and_the_directory_below_each_writable_bind_holding_it(tmp_path):
    project = tmp_path / "p"
    (project / ".aew" / "state").mkdir(parents=True)
    real = os.path.realpath(project)
    lead = L.Layout(role="lead", access="write", bwrap="/usr/bin/bwrap", writable=(real,),
                    readonly=(os.path.join(real, ".aew"),), visible=(real,))
    assert probe._stores(lead) == [{"store": os.path.join(real, ".aew", "state"),
                                    "below": [os.path.join(real, ".aew")]}]
    worker = dataclasses.replace(lead, writable=(str(tmp_path / "scratch"),), readonly=())
    assert probe._stores(worker) == [{"store": os.path.join(real, ".aew", "state"), "below": []}]
    assert probe._stores(dataclasses.replace(lead, visible=())) == []
