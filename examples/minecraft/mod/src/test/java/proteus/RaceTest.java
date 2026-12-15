package proteus;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.DataInputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.Test;

/** The public simulator against the 132 reference sessions shipped as test resources. */
class RaceTest {
    record Expected(boolean replay, int cancel, int match, int[] ticks, int[] values) {
        int at(int t) {
            int k = 0;
            while (k + 1 < ticks.length && ticks[k + 1] <= t) {
                k++;
            }
            return values[k];
        }
    }

    static List<Expected> expected(String policy) throws Exception {
        try (InputStream in = RaceTest.class.getResourceAsStream("/proteus/" + policy + "expected")) {
            DataInputStream f = new DataInputStream(in);
            int n = f.readInt();
            List<Expected> out = new ArrayList<>();
            for (int i = 0; i < n; i++) {
                boolean replay = f.readInt() == 1;
                int cancel = f.readInt();
                int match = f.readInt();
                int count = f.readInt();
                int[] t = new int[count];
                int[] v = new int[count];
                for (int j = 0; j < count; j++) {
                    t[j] = f.readInt();
                    v[j] = f.readInt();
                }
                out.add(new Expected(replay, cancel, match, t, v));
            }
            return out;
        }
    }

    static String compare(int[] got, Expected e) {
        if (got.length != Session.WINDOW) {
            return "length " + got.length;
        }
        for (int t = -Session.BEFORE; t <= Session.AFTER; t++) {
            if (got[t + Session.BEFORE] != e.at(t)) {
                return "tick " + t + " got " + got[t + Session.BEFORE] + " expected " + e.at(t);
            }
        }
        return null;
    }

    @Test
    void all132SessionsMatchTheReference() throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(2);
        try {
            List<Future<String>> results = new ArrayList<>();
            for (String policy : new String[] {"fill", "cancel"}) {
                List<Expected> cases = expected(policy);
                assertEquals(66, cases.size());
                for (int i = 0; i < cases.size(); i++) {
                    Expected e = cases.get(i);
                    int idx = i;
                    results.add(pool.submit(() -> {
                        Race r = new Race(policy.equals("cancel"));
                        String why = compare(r.run(e.cancel - e.match, e.replay), e);
                        return why == null ? null : policy + " case " + idx + ": " + why;
                    }));
                }
            }
            int pass = 0;
            for (Future<String> f : results) {
                assertNull(f.get());
                pass++;
            }
            assertEquals(132, pass);
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    void repeatedCallsInAnyOrderAreIdentical() {
        Race r = new Race(true);
        int[] a = r.run(0, true);
        int[] b = r.run(-16, false);
        int[] c = r.run(0, true);
        int[] d = new Race(true).run(-16, false);
        assertArrayEquals(a, c);
        assertArrayEquals(b, d);
    }

    @Test
    void tickBudgetsDoNotChangeTheResult() {
        Race r = new Race(false);
        Session s = r.session(1, true);
        int[] budgets = {1, 3, 2400, 8, 40, 160, 7, 1};
        for (int n = 0; !s.finished(); n++) {
            int b = budgets[n % budgets.length];
            int ran = s.advance(b);
            assertTrue(ran > 0 && ran <= b);
        }
        assertArrayEquals(r.run(1, true), s.window());
    }

    @Test
    void offsetsOutsideTheGridAreRejected() {
        Race r = new Race(false);
        assertThrows(IllegalArgumentException.class, () -> r.run(17, false));
        assertThrows(IllegalArgumentException.class, () -> r.run(-17, false));
    }

    @Test
    void policiesDifferOnlyInRow15() {
        assertEquals(List.of(15), Programs.changedRows(Programs.venue(false), Programs.venue(true)));
        assertEquals(100, Programs.entryCount(Programs.venue(false)));
    }

    static Observer observe(boolean cancelFirst, int offset, boolean replay) {
        Session s = new Race(cancelFirst).session(offset, replay);
        Observer o = new Observer();
        while (!s.finished()) {
            s.advance(997);
            o.feed(s);
        }
        assertEquals(Session.Phase.DONE, s.phase());
        return o;
    }

    @Test
    void tieWithFillPriorityAndReplayFoolsBothFaultyGateways() {
        Observer o = observe(false, 0, true);
        assertEquals("FILL", o.verdict());
        assertEquals(32, o.matchAt);
        assertEquals(32, o.cancelAt);
        assertEquals(36, o.filledAt);
        List<int[]> ev = o.events();
        assertNull(Ledger.check(ev));
        assertEquals(4, ev.size());
        assertArrayEquals(new int[] {3, 'A', 7, 100}, ev.get(0));
        assertArrayEquals(new int[] {4, 'E', 7, 100}, ev.get(1));
        assertArrayEquals(new int[] {5, 'I', 7, 0}, ev.get(2));
        assertArrayEquals(new int[] {4, 'E', 7, 100}, ev.get(3));
        assertEquals(100, Ledger.position(ev, Ledger.Gateway.REFERENCE));
        assertEquals(0, Ledger.position(ev, Ledger.Gateway.SEQUENCE_ONLY));
        assertEquals(200, Ledger.position(ev, Ledger.Gateway.NO_DEDUP));
        assertEquals(0, o.framingErrors);
    }

    @Test
    void tieWithCancelPriorityCancels() {
        Observer o = observe(true, 0, false);
        assertEquals("CANCEL", o.verdict());
        assertEquals(36, o.canceledAt);
        List<int[]> ev = o.events();
        assertEquals(2, ev.size());
        assertArrayEquals(new int[] {4, 'C', 7, 100}, ev.get(1));
        for (Ledger.Gateway g : Ledger.Gateway.values()) {
            assertEquals(0, Ledger.position(ev, g));
        }
    }

    @Test
    void oneClockLaterMatchWinsEvenWithCancelPriority() {
        Observer o = observe(true, 1, false);
        assertEquals("FILL", o.verdict());
        assertEquals(33, o.cancelAt);
    }

    @Test
    void earlyCancelWinsWithFillPriority() {
        Observer o = observe(false, -1, false);
        assertEquals("CANCEL", o.verdict());
        assertEquals(31, o.cancelAt);
        assertEquals(35, o.canceledAt);
    }

    @Test
    void uartDecoderRejectsBadStopBits() {
        UartDecoder d = new UartDecoder();
        int got = UartDecoder.NONE;
        for (int i = 0; i < 400 && got == UartDecoder.NONE; i++) {
            got = d.feed(i < 5 ? 1 : 0);
        }
        assertEquals(UartDecoder.FRAMING_ERROR, got);
    }

    @Test
    void ledgerRejectsMalformedSessions() {
        assertTrue(Ledger.check(List.of(new int[] {3, 'A', 7, 100})) != null);
        assertTrue(Ledger.check(List.of(new int[] {3, 'A', 7, 100}, new int[] {4, 'E', 8, 100}, new int[] {5, 'I', 8, 0})) != null);
        assertNull(Ledger.check(List.of(new int[] {3, 'J', 7, 0})));
    }
}
