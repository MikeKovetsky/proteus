# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Capture both venue policies and minimize gateway failures from the wire."""

import hashlib
import json
from pathlib import Path

from bakeoff.cand_table.entry import parse_image_v2

from .bench import Pair, decode_trial
from .client import CLIENTS
from .racer import RADIUS, compile_racer, source
from .search import explore
from .venue import compile_venue

POLICIES = ("fill", "cancel")
DEFAULT = Path(__file__).resolve().parent / "build"


def _sweep(pair):
    captures = {}
    results = {}

    def run(offset, replay):
        trial = pair.trial(offset, replay)
        if captures.setdefault((offset, replay), trial) != trial:
            raise ValueError("nonreproducible pad trace at offset %+d, replay=%s" % (offset, replay))
        return trial.frames

    # Execute each sweep and every minimized witness again on the chips.
    # Neither the validator nor the gateways receive the program identity.
    for client in CLIENTS:
        result = explore(run, client, RADIUS)
        results[client] = result
    if results["correct"]["failures"]:
        raise ValueError("the reference ledger diverged from the exchange")
    cases = []
    for i, reference in enumerate(results["correct"]["cases"]):
        offset, replay = reference["offset"], reference["replay"]
        trial = captures[offset, replay]
        positions = {c: res["cases"][i]["actual"] for c, res in results.items()}
        cases.append(dict(offset=offset, replay=replay, expected=reference["expected"],
                          positions=positions, **trial.evidence()))
    for result in results.values():
        del result["cases"]
    return dict(inferred=results["correct"]["tie"], results=results, cases=cases)


def _programs():
    programs = {policy: compile_venue(policy) for policy in POLICIES}
    programs["racer"] = compile_racer()
    return programs


def capture(programs, gate=False):
    """Generate one deterministic report. All clocks are relative to ARMED."""
    tables = [parse_image_v2(programs[p].image)[1] for p in POLICIES]
    changed = [i for i, (a, b) in enumerate(zip(*tables)) if a != b]
    if len(changed) != 1 or len(tables[0]) != len(tables[1]):
        raise ValueError("venue programs must differ at exactly one SRAM address")
    images = {name: dict(sha256=hashlib.sha256(prog.image).hexdigest(),
                         entries=prog.entries, bytes=len(prog.image)) for name, prog in programs.items()}
    report = dict(format=1, clock_hz=60_000_000, radius=RADIUS, images=images,
                  tie_row=changed[0], profiles={})
    for policy in POLICIES:
        with Pair(programs[policy].image, programs["racer"].image) as pair:
            profile = _sweep(pair)
            if profile["inferred"] != policy:
                raise ValueError("wrong tie policy inferred from the wire")
            report["profiles"][policy] = profile
            if gate and policy == "cancel":
                from .exposure import experiment
                report["exposure"] = experiment(lambda order, qty: pair.trial(1, False, order, qty).frames)
    left, right = [report["profiles"][p]["cases"] for p in POLICIES]
    for a, b in zip(left, right):
        if a["offset"] == 0:
            if a["winner"] == b["winner"]:
                raise ValueError("the tie row had no effect on a simultaneous arrival")
        elif a != b:
            raise ValueError("changing the tie row affected a strict race")
    return report


def write_json(path, data):
    path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def _render(folder, report):
    template = Path(__file__).with_name("replay.html.in").read_text(encoding="utf-8")
    payload = json.dumps(report, separators=(",", ":")).replace("<", "\\u003c")
    (folder / "replay.html").write_text(template.replace("__CAPTURE__", payload), encoding="utf-8")


def record(folder, gate=False):
    programs = _programs()
    report = capture(programs, gate)
    folder.mkdir(parents=True, exist_ok=True)
    for name, prog in programs.items():
        (folder / (name + ".bin")).write_bytes(prog.image)
    (folder / "racer.fsm").write_text(source(), encoding="utf-8")
    write_json(folder / "report.json", report)
    _render(folder, report)
    return report


def replay(folder):
    """Refuse stale programs, then compare the entire fresh run, including pins."""
    programs = _programs()
    for name, prog in programs.items():
        if (folder / (name + ".bin")).read_bytes() != prog.image:
            raise ValueError("image mismatch for " + name)
    if (folder / "racer.fsm").read_text(encoding="utf-8") != source():
        raise ValueError("scheduler source changed")
    saved = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    report = capture(programs, "exposure" in saved)
    if report != saved:
        raise ValueError("the saved report differs from a fresh RTL run")
    return report


def _verified_grid(profile, policy):
    """Rebuild every schedule, ledger and minimized witness from the saved pads."""
    cases = profile["cases"]
    grid = {}
    for case in cases:
        pins = case["pins"]
        if not pins:
            raise ValueError("missing pad log")
        trial = decode_trial(pins, pins[-1][0])
        offset = trial.cancel - trial.match
        if type(case["replay"]) is not bool or type(case["offset"]) is not int or case["offset"] != offset:
            raise ValueError("saved schedule disagrees with request pins")
        if any(case[k] != value for k, value in trial.evidence().items()):
            raise ValueError("saved events disagree with captured pins")
        grid[offset, case["replay"]] = trial.frames
    if len(cases) != len(grid) or len(grid) != 2 * (2 * RADIUS + 1) or profile["inferred"] != policy:
        raise ValueError("invalid capture grid")
    for client in CLIENTS:
        result = explore(lambda o, r: grid[o, r], client, RADIUS)
        for expected, captured in zip(result.pop("cases"), cases):
            if any(expected[k] != captured[k] for k in ("offset", "replay", "expected", "winner", "frames")):
                raise ValueError("saved case disagrees with the wire oracle")
            if expected["actual"] != captured["positions"][client]:
                raise ValueError("saved position disagrees with the gateway")
        if result["tie"] != policy or result != profile["results"][client]:
            raise ValueError("saved results disagree with the wire oracle")
    return grid


def check_account(folder):
    """Replay the complete captured grid into unmodified offline Qubx accounts."""
    from .qubx_replay import check, VERSION
    raw = (folder / "report.json").read_bytes()
    saved = json.loads(raw)
    if saved["format"] != 1 or saved["clock_hz"] != 60_000_000 or saved["radius"] != RADIUS:
        raise ValueError("unexpected capture format or clock")
    grids = {policy: _verified_grid(saved["profiles"][policy], policy) for policy in POLICIES}
    sessions = []
    for policy in POLICIES:
        cases = saved["profiles"][policy]["cases"]
        for captured in cases:
            offset, replayed = captured["offset"], captured["replay"]
            outcome = check(grids[policy][offset, replayed])
            expected = captured["expected"]
            status = "FILLED" if expected else "CANCELED"
            if (outcome["position"], outcome["status"], outcome["deals"]) != (expected, status, int(bool(expected))):
                raise ValueError("Qubx divergence at %s %+d replay=%s: %r" % (policy, offset, replayed, outcome))
            captured["positions"]["qubx"] = outcome["position"]
            sessions.append(dict(policy=policy, offset=offset, replay=replayed, **outcome))
        saved["profiles"][policy]["results"]["qubx"] = dict(failures=0, trials=len(cases), witness=None)
    result = dict(version=VERSION, sessions=sessions, report_sha256=hashlib.sha256(raw).hexdigest())
    write_json(folder / "qubx.json", result)
    _render(folder, dict(saved, qubx=VERSION))
    return result
