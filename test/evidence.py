# SPDX-License-Identifier: Apache-2.0
"""Render the recorded results in WRITEUP.md. This never runs or counts tests."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN = "<!-- verification:begin -->"
END = "<!-- verification:end -->"


def rtl_hash():
    # Equivalent to shasum -a 256 src/*.v | shasum -a 256 from the repository root.
    digest = hashlib.sha256()
    for path in sorted((ROOT / "src").glob("*.v")):
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f"{file_hash}  src/{path.name}\n".encode())
    return digest.hexdigest()


def render(data):
    rows = [
        f"Local snapshot from {data['date']} for RTL fingerprint `{data['rtl_sha256'][:16]}`. "
        f"Tools were {data['tools']}. Protocol simulations target {data['clock_mhz']} MHz unless stated.",
        "",
        "| Check | Observed result | Reproduce from the repository root |",
        "|---|---|---|",
    ]
    for name, result, *commands in data["suites"]:
        run = "<br>".join(f"`{cmd}`" for cmd in commands)
        rows.append(f"| {name} | {result} | {run} |")
    old = data["routed_baseline"]
    rows.extend(["", f"**Earlier ASIC layout** at [`{old['commit'][:7]}`]({old['run']}). {old['summary']}"])
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="flag stale RTL or an out-of-date results table")
    args = parser.parse_args()
    data = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    if rtl_hash() != data["rtl_sha256"]:
        raise SystemExit("RTL changed since the measurements. Reverify before refreshing the snapshot.")
    path = ROOT / "WRITEUP.md"
    original = path.read_text(encoding="utf-8")
    before, body = original.split(BEGIN)
    _, after = body.split(END)
    updated = before + BEGIN + "\n" + render(data) + "\n" + END + after
    if updated != original:
        if args.check:
            raise SystemExit("Results table differs from docs/verification.json. Run python3 test/evidence.py.")
        path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
