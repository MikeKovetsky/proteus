# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Commit a private book, learn from pins, freeze a program, then reveal and compare."""

import hashlib
import json
from pathlib import Path

from bakeoff.cand_table.compiler import compile_file
from bakeoff.cand_table.entry import parse_image_v2
from examples.adversarial_exchange.racer import compile_racer

from . import equivalence, gateway, probe, referee, silicon, verify

HERE = Path(__file__).resolve().parent
FROZEN = ("model.json", "queries.json", "clone.bin", "clone.fsm", "racer.bin", "receiver.bin")


def document(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def freeze(folder, commitment, identity, rows, stats, queries):
    """Only a digest of the card is available to this step."""
    if identity != probe.fingerprint():
        raise ValueError("learner changed during the experiment")
    equivalence.audit_queries(rows, stats, queries)
    compiled = silicon.compile_model(rows)
    if compiled.unreached:
        raise ValueError("unreachable code in the compiled program")
    _, _, tcam = parse_image_v2(compiled.image)
    rules = equivalence.read_rules(rows)
    files = {"model.json": document(rows), "queries.json": document(queries),
             "clone.bin": compiled.image, "clone.fsm": silicon.source(rows).encode(),
             "racer.bin": compile_racer().image, "receiver.bin": compile_file(probe.UART).image}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    receipt = dict(version=1, commitment=commitment, learner=identity, rules=rules,
                   stats=dict(stats, entries=compiled.entries, bytes=len(compiled.image), tcam=len(tcam)),
                   files={name: digest(data) for name, data in files.items()})
    raw = document(receipt)
    (folder / "receipt.json").write_bytes(raw)
    return digest(raw)


def restore(folder, expected=None):
    raw = (folder / "receipt.json").read_bytes()
    if expected is not None and expected != digest(raw):
        raise ValueError("receipt does not match the recorded digest")
    receipt = json.loads(raw)
    if receipt["version"] != 1 or set(receipt["files"]) != set(FROZEN):
        raise ValueError("wrong receipt format")
    files = {}
    for name in FROZEN:
        files[name] = (folder / name).read_bytes()
        if digest(files[name]) != receipt["files"][name]:
            raise ValueError("frozen file changed: " + name)
    card = json.loads((folder / "reveal.json").read_bytes())
    if referee.commitment(card) != receipt["commitment"]:
        raise ValueError("revealed card differs from commitment")
    rows = json.loads(files["model.json"])
    if (silicon.source(rows).encode() != files["clone.fsm"]
            or silicon.compile_model(rows).image != files["clone.bin"]
            or compile_racer().image != files["racer.bin"]
            or compile_file(probe.UART).image != files["receiver.bin"]):
        raise ValueError("programs no longer reproduce from the frozen model")
    equivalence.audit_queries(rows, receipt["stats"], json.loads(files["queries.json"]))
    if (receipt["rules"] != equivalence.read_rules(rows) or
            receipt["rules"] != dict(clips=card["clips"], ties=card["ties"])):
        raise ValueError("inferred rules differ from the revealed venue")
    return card, rows, files["clone.bin"], receipt


def compare(folder, expected=None):
    card, rows, image, receipt = restore(folder, expected)
    proof = equivalence.prove(card, rows)
    # The replacement is loaded from the frozen binary. The original starts
    # in a new simulator after reveal. Neither can inspect its peer.
    with referee.Teacher(card) as teacher:
        report = verify.check(teacher, rows, image)
    return dict(receipt=receipt, receipt_sha256=digest(document(receipt)), proof=proof, **report)


def record(folder, card, say=print):
    target, identity = referee.commitment(card), probe.fingerprint()
    say("Venue commitment   " + target)
    say("Learner SHA-256    " + identity)
    with referee.Teacher(card) as teacher:
        rows, stats, queries = probe.learn(teacher)
    frozen = freeze(folder, target, identity, rows, stats, queries)
    say("Frozen receipt     " + frozen)
    say("%(queries)d queries, %(frames)d UART bytes, %(states)d learned states." % stats)
    (folder / "reveal.json").write_bytes(referee.encode(card))
    say("Revealed. Comparing original and replacement at all 33 offsets.")
    report = compare(folder, frozen)
    raw = document(report)
    (folder / "report.json").write_bytes(raw)
    (folder / "report.sha256").write_text(digest(raw) + "\n", encoding="ascii")
    return report


def _saved_report(folder):
    raw = (folder / "report.json").read_bytes()
    if digest(raw) != (folder / "report.sha256").read_text(encoding="ascii").strip():
        raise ValueError("saved report checksum failed")
    return raw


def replay(folder, expected=None):
    regenerated = compare(folder, expected)
    if document(regenerated) != _saved_report(folder):
        raise ValueError("saved evidence differs from a fresh run")
    return regenerated


def verified_corpus(folder):
    """Validate the saved replay inputs even in a Python environment without CAD."""
    from itertools import product

    _, rows, _, receipt = restore(folder)
    raw = _saved_report(folder)
    report = json.loads(raw)
    if report["receipt"] != receipt or report["receipt_sha256"] != digest(document(receipt)):
        raise ValueError("report does not match the frozen receipt")
    words = [list(w) for n in range(1, gateway.SHORT_LIMIT + 1) for w in product(range(7), repeat=n)]
    if [c["actions"] for c in report["corpus"]] != words:
        raise ValueError("missing or reordered wire histories")
    for case in report["corpus"]:
        events, _ = equivalence.run(rows, case["actions"])
        if case["events"] != events or case["expected"] != gateway.position(events):
            raise ValueError("captured tape disagrees with frozen model")
    return report, digest(raw)


def accounts_replay(folder):
    """Find the first observable status change on duplicate delivery, if any."""
    from . import accounts

    report, signature = verified_corpus(folder)
    results = []
    for rejection_first in (False, True):
        changes, witness = [], None
        for case in report["corpus"]:
            events = case["events"]
            outcome = accounts.check(events, rejection_first=rejection_first)
            fills = [0, 0]
            deals = 0
            for (event, repeat), actual in zip(gateway.checked(events), outcome["observations"]):
                if not repeat and event["kind"] == "fill":
                    fills[event["order"] - 1] += event["qty"]
                    deals += 1
                if sum(fills) != actual["position"]:
                    raise ValueError("Qubx position mismatch on %r" % case)
            if (outcome["deals"], outcome["filled"], outcome["position"]) != (deals, fills, case["expected"]):
                raise ValueError("Qubx ledger mismatch on %r" % case)
            if outcome["status_changes_on_replay"]:
                changes.append(case["actions"])
                if witness is None:
                    witness = dict(case=case, outcome=outcome,
                                   control=accounts.check(events, rejection_first=not rejection_first))
        results.append(dict(rejection_first=rejection_first, histories=len(report["corpus"]),
                            changes=changes, witness=witness))
    result = dict(version=accounts.VERSION, report_sha256=signature, runs=results)
    (folder / "qubx.json").write_bytes(document(result))
    return report, result
