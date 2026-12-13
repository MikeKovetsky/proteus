# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Copy as main.py next to pico2_host.py on the host Pico 2. Leave UART off."""

import binascii

from pico2_host import Pico2Host


class ProbeBridge(Pico2Host):
    def __init__(self):
        super().__init__(use_uart=False)

    def handle_line(self, line):
        parts = line.split()
        try:
            if parts == ["PING"]:
                reply = super().handle_line(line)
                reply["spi_probe"] = 1
                return reply
            if len(parts) == 2 and parts[0] == "LOAD":
                return {"ok": self.load(binascii.unhexlify(parts[1]))}
            if len(parts) == 3 and parts[0] == "X":
                want = int(parts[1])
                if not 0 <= want <= 1024 or len(parts[2]) > 4096:
                    raise ValueError("probe batch too large")
                data, err = self.exchange(binascii.unhexlify(parts[2]), want)
                if data is None or err or len(data) != want:
                    raise ValueError("probe link failed")
                return {"ok": True, "data": binascii.hexlify(data).decode()}
            if parts == ["STOP"]:
                self.reset()  # stop the engine and release the FPGA pins
                return {"ok": True}
        except (ValueError, TypeError) as error:
            return {"ok": False, "error": str(error)}
        return {"ok": False, "error": "unknown probe command"}


if __name__ == "__main__":
    ProbeBridge().serve_forever()
