# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Stop-and-wait order gate demo using Verilator or the Pico 2 bridge.

P0 receives [opcode, symbol, price, quantity] over 8N1 at 20 chip clocks/bit.
P1 returns four tentative bytes followed by a 0x00 commit byte. Accept them
only with the matching audit. A kill after commitment cannot recall the frame.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bakeoff.cand_table.compiler import compile_file  # noqa: E402

HERE = Path(__file__).resolve().parent
FSM_PATH = HERE / "risk_gate.fsm"
SIM_BIN = HERE / "build" / "sim_risk_gate"

CLK_HZ = 60_000_000

OP_NEW_ORDER = 0x4F  # 'O'
OP_CANCEL = 0x58     # 'X'
OP_HEARTBEAT = 0x48  # 'H'

AUDIT_NAMES = {
    0xA0: "PASS_NEW_ORDER",
    0xA1: "PASS_CANCEL",
    0xA2: "PASS_HEARTBEAT",
    0xE1: "DROP_RATE_LIMIT",
    0xE2: "DROP_KILL_SWITCH",
    0xE3: "DROP_BAD_OPCODE",
    0xE4: "DROP_FAT_FINGER",
}

SYMBOLS = {
    1: ("BTCUSDT", 95000.0, 10.0),
    2: ("ETHUSDT", 3200.0, 1.0),
    3: ("SOLUSDT", 210.0, 0.25),
}


@dataclass
class OrderFrame:
    opcode: int
    sym_id: int
    price_tick: int
    qty: int

    def to_bytes(self) -> bytes:
        return bytes([self.opcode, self.sym_id, self.price_tick, self.qty])

    @classmethod
    def from_bytes(cls, data: bytes) -> Optional["OrderFrame"]:
        if len(data) != 4:
            return None
        return cls(data[0], data[1], data[2], data[3])

    def label(self) -> str:
        op_s = {OP_NEW_ORDER: "NEW", OP_CANCEL: "CXL", OP_HEARTBEAT: "HB "}.get(self.opcode, f"0x{self.opcode:02X}")
        sym = SYMBOLS.get(self.sym_id, (f"SYM{self.sym_id}", 100.0, 1.0))[0]
        return f"{op_s} {sym:7s} px={self.price_tick:3d} qty={self.qty:3d}"


@dataclass
class GateResult:
    sent: OrderFrame
    forwarded: Optional[OrderFrame]
    raw_tx: bytes
    audits: List[int]
    lat_clks: int
    kill_resp_clks: int
    tx_abort: bool
    alert_rl: bool
    alert_kill: bool
    overflow: bool
    trace: List[Tuple[int, int]] = field(default_factory=list)  # list of (pins, delta_clks)

    clock_hz: int = CLK_HZ
    trace_truncated: bool = False

    @property
    def passed(self) -> bool:
        return self.forwarded is not None and self.forwarded == self.sent

    @property
    def lat_ns(self) -> Optional[float]:
        return None if self.lat_clks < 0 else self.lat_clks * 1e9 / self.clock_hz

    @property
    def kill_resp_ns(self) -> Optional[float]:
        return None if self.kill_resp_clks < 0 else self.kill_resp_clks * 1e9 / self.clock_hz

    @property
    def verdict(self) -> str:
        if not self.audits:
            return "NO_AUDIT"
        return "+".join(AUDIT_NAMES.get(a, f"0x{a:02X}") for a in self.audits)


class OrderGate:
    """Interface between a strategy and the simulated order receiver."""

    def submit(self, order: OrderFrame, *, kill_mid_tx_clks: int = -1, arm_trace: int = 0) -> GateResult:
        raise NotImplementedError

    def set_kill_switch(self, armed: bool) -> dict:
        raise NotImplementedError

    def advance_us(self, us: float) -> dict:
        raise NotImplementedError


class ProteusHardwareGate(OrderGate):
    """Hardware-in-the-loop OrderGate driving unmodified Proteus RTL v2 via Verilator or Pico 2 USB-serial."""

    def __init__(
        self,
        fsm_path: Path = FSM_PATH,
        sim_bin: Path = SIM_BIN,
        serial_port: Optional[str] = None,
        serial_baud: int = 115200,
    ):
        self.fsm_path = fsm_path
        self.sim_bin = sim_bin
        self.serial_port = serial_port
        self.clock_hz = CLK_HZ
        self.can_inject = True
        self.can_drive_kill = True
        self.compiled = compile_file(fsm_path)
        self._proc = None
        self._ser = None

        if serial_port:
            try:
                import serial  # type: ignore
            except ImportError as exc:
                raise RuntimeError("pyserial required for --serial mode: `pip install pyserial`") from exc
            self._ser = serial.Serial(serial_port, serial_baud, timeout=2.0)
            try:
                info = self._cmd("PING")
                if info.get("protocol") != 2 or not info.get("clock_hz"):
                    raise RuntimeError("install the Pico bridge with commit trailer support")
                self.clock_hz = int(info["clock_hz"])
                self.can_drive_kill = bool(info.get("drive_kill"))
                self.can_inject = bool(info.get("inject_kill"))
            except Exception:
                self.close()
                raise
        else:
            if not sim_bin.exists():
                raise FileNotFoundError(f"Verilator simulator not built: {sim_bin}. Run `make -C {HERE} sim`.")
            self._proc = subprocess.Popen(
                [str(sim_bin)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        try:
            resp = self._cmd(f"LOAD {self.compiled.image.hex()}")
            if not resp.get("running") or resp.get("overflow"):
                raise RuntimeError(f"Failed to load Proteus risk_gate image: {resp}")
        except Exception:
            self.close()
            raise

    def _cmd(self, line: str) -> dict:
        reply = self._exchange(line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error", "gate rejected command"))
        return reply

    def _exchange(self, line: str) -> dict:
        if self._ser is not None:
            self._ser.write((line + "\n").encode("ascii"))
            self._ser.flush()
            out = self._ser.readline().decode("utf-8", errors="replace")
            if not out:
                raise RuntimeError("Pico 2 serial bridge timed out")
            return json.loads(out)
        assert self._proc and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()
        out = self._proc.stdout.readline()
        if not out:
            raise RuntimeError("Proteus simulator exited unexpectedly")
        return json.loads(out)

    def submit(self, order: OrderFrame, *, kill_mid_tx_clks: int = -1, arm_trace: int = 0) -> GateResult:
        if kill_mid_tx_clks >= 0 and not self.can_inject:
            raise RuntimeError("bridge cannot schedule a mid-transmission kill")
        resp = self._cmd(f"SEND_FRAME {order.to_bytes().hex()} {kill_mid_tx_clks} {arm_trace}")
        raw_tx = bytes.fromhex(resp["tx_hex"])
        audits = list(bytes.fromhex(resp["audits_hex"]))
        # A valid UART stop bit does not imply authorization. The fifth byte
        # commits the preceding four. Fail closed on stale, missing or mixed audits.
        forwarded = None
        if (len(raw_tx) == 5 and raw_tx[4] == 0 and not resp["tx_abort"] and not resp["overflow"]
                and raw_tx[:4] == order.to_bytes()
                and audits == [{OP_NEW_ORDER: 0xA0, OP_CANCEL: 0xA1, OP_HEARTBEAT: 0xA2}.get(order.opcode)]):
            forwarded = OrderFrame.from_bytes(raw_tx[:4])
        return GateResult(
            sent=order,
            forwarded=forwarded,
            clock_hz=self.clock_hz,
            trace_truncated=bool(resp.get("trace_truncated")),
            raw_tx=raw_tx,
            audits=audits,
            lat_clks=resp["lat_clks"],
            kill_resp_clks=resp["kill_resp_clks"],
            tx_abort=resp["tx_abort"],
            alert_rl=bool(resp["alert_rl"]),
            alert_kill=bool(resp["alert_kill"]),
            overflow=bool(resp["overflow"]),
            trace=[(int(p), int(d)) for p, d in resp.get("trace", [])],
        )

    def set_kill_switch(self, armed: bool) -> dict:
        if not self.can_drive_kill:
            raise RuntimeError("KILL_N is input-only on this bridge")
        return self._cmd(f"SET_KILL {1 if armed else 0}")

    def advance_us(self, us: float) -> dict:
        clks = max(1, int(round(us * self.clock_hz / 1e6)))
        return self._cmd(f"ADVANCE {clks}")

    def close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        if self._proc:
            if self._proc.poll() is None:
                try:
                    self._cmd("QUIT")
                except Exception:
                    pass
                self._proc.terminate()
                self._proc.wait(timeout=3)
            if self._proc.stdin:
                self._proc.stdin.close()
            if self._proc.stdout:
                self._proc.stdout.close()
            self._proc = None

    def __enter__(self) -> "ProteusHardwareGate":
        return self

    def __exit__(self, *args) -> None:
        self.close()


class SimulatedOME:
    """Minimal Qubx-style Order Matching Engine receiving orders off Proteus TX wire P1."""

    def __init__(self):
        self.filled_orders: int = 0
        self.cancelled_orders: int = 0
        self.heartbeats: int = 0
        self.position_qty: Dict[str, int] = {v[0]: 0 for v in SYMBOLS.values()}
        self.notional_usd: float = 0.0

    def on_wire_frame(self, frame: OrderFrame) -> str:
        sym, base_px, tick_sz = SYMBOLS.get(frame.sym_id, (f"SYM{frame.sym_id}", 100.0, 1.0))
        px = base_px + (frame.price_tick - 128) * tick_sz
        if frame.opcode == OP_NEW_ORDER:
            self.filled_orders += 1
            self.position_qty[sym] = self.position_qty.get(sym, 0) + frame.qty
            self.notional_usd += px * frame.qty
            return f"FILL {sym} +{frame.qty} @ ${px:,.2f}"
        if frame.opcode == OP_CANCEL:
            self.cancelled_orders += 1
            return f"CXL_ACK {sym} qty={frame.qty}"
        if frame.opcode == OP_HEARTBEAT:
            self.heartbeats += 1
            return f"HB_ACK seq={frame.qty}"
        return f"UNKNOWN_OP 0x{frame.opcode:02X}"


def render_port3_waveform(trace: List[Tuple[int, int]], max_cols: int = 60,
                          clock_hz: int = CLK_HZ, truncated: bool = False) -> List[str]:
    """Render Port-3 hardware pin-change trace events as crisp ASCII logic-analyzer traces."""
    if not trace:
        return ["  (no Port-3 trace events captured)"]
    # Expand events into proportional visual columns
    names = ["P0 RX_IN  ", "P1 TX_OUT ", "P2 RL_ALRT", "P3 KILL_AL", "P4 KILL_N "]
    # The delta belongs to the interval *ending* at the new pin value.
    # The level before the first event is unknown. Include the final endpoint.
    total_clks = sum(delta for _, delta in trace[1:])
    cols = max(1, min(max_cols, total_clks + 1))
    samples: List[int] = []
    idx = elapsed = 0
    for column in range(cols):
        at = column * total_clks // max(1, cols - 1)
        while idx + 1 < len(trace) and elapsed + trace[idx + 1][1] <= at:
            idx += 1
            elapsed += trace[idx][1]
        samples.append(trace[idx][0])
    warning = " [TRUNCATED]" if truncated else ""
    lines = [f"  Port-3 trace ({len(trace)} events, {total_clks} clocks = "
             f"{total_clks * 1e9 / clock_hz:.0f} ns @ {clock_hz / 1e6:g} MHz){warning}"]
    for bit, name in enumerate(names):
        row = []
        prev = None
        for p in samples:
            v = (p >> bit) & 1
            if prev is not None and v != prev:
                row.append("╱" if v else "╲")
            else:
                row.append("‾" if v else "_")
            prev = v
        lines.append(f"  {name} |{''.join(row)}|")
    return lines
