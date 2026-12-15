// SPDX-License-Identifier: Apache-2.0
// Run the public simulator from the built mod. The oracle never enters this JVM.
import java.io.BufferedOutputStream;
import java.io.DataOutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HexFormat;
import proteus.Chip;
import proteus.Ledger;
import proteus.Observer;
import proteus.Race;
import proteus.Session;

public final class Probe {
    public static void main(String[] args) throws Exception {
        try (var out = new DataOutputStream(new BufferedOutputStream(System.out))) {
            if (args[0].equals("negative")) {
                sample(out, new Race(false).run(0, false));
                return;
            }
            var reports = new StringBuilder();
            for (boolean cancelFirst : new boolean[]{false, true}) {
                var pair = new Race(cancelFirst);
                for (int offset = -16; offset <= 16; offset++) {
                    for (boolean replay : new boolean[]{false, true}) {
                        var session = pair.session(offset, replay);
                        reports.append(observe(session)).append('\n');
                        sample(out, session.window());
                    }
                }
            }
            Files.writeString(Path.of(args[0]), reports);
            // Capture both sets of SRAMs separately for the same tied, replayed order.
            for (boolean cancel : new boolean[]{false, true}) {
                var session = new Race(cancel).session(0, true);
                session.runToEnd();
                sample(out, session.window());
                for (Chip chip : new Chip[]{session.venue, session.racer}) {
                    for (int i = 0; i < 512; i++) out.writeLong(chip.entry(i));
                }
            }
        }
    }

    private static String observe(Session session) {
        var observer = new Observer();
        int[] budgets = {1, 63, 64, 128, 7, 11};
        for (int n = 0; !session.finished(); n++) {
            int budget = budgets[n % budgets.length];
            int ran = session.advance(budget);
            if (ran <= 0 || ran > budget || n > 30000)
                throw new AssertionError("simulator failed to honor a tick budget");
            observer.feed(session);
        }
        var events = observer.events();
        if (observer.framingErrors != 0 || observer.receiving() || observer.pendingBytes() != 0
                || Ledger.check(events) != null) throw new AssertionError("invalid UART event stream");
        var bytes = new StringBuilder();
        for (int value : observer.bytes()) bytes.append(HexFormat.of().toHexDigits((byte) value));
        return observer.matchAt + " " + observer.cancelAt + " "
            + Math.max(observer.filledAt, observer.canceledAt) + " " + observer.verdict() + " " + bytes
            + " " + Ledger.position(events, Ledger.Gateway.REFERENCE)
            + " " + Ledger.position(events, Ledger.Gateway.SEQUENCE_ONLY)
            + " " + Ledger.position(events, Ledger.Gateway.NO_DEDUP);
    }

    private static void sample(DataOutputStream out, int[] pins) throws Exception {
        if (pins.length != 3941) throw new AssertionError("wrong capture length");
        for (int mask : pins) {
            if ((mask & ~0x9f) != 0) throw new AssertionError("unexpected pad bit");
            out.write(mask);
        }
    }
}
