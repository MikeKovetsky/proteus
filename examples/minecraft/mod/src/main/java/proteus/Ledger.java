package proteus;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Three gateways booking the same decoded event stream, ported from
 * examples/adversarial_exchange/client.py. The reference checks the event type and recognises a
 * replay by order and sequence. "Sequence only" assumes event 4 acknowledges its pending cancel.
 * "No dedup" books a repeated execution twice.
 */
public final class Ledger {
    public static final int ACCEPT = 'A';
    public static final int FILL = 'E';
    public static final int CANCELED = 'C';
    public static final int TOO_LATE = 'I';
    public static final int REJECT = 'J';

    public enum Gateway {
        REFERENCE("Reference", "checks event type, dedups by order+sequence"),
        SEQUENCE_ONLY("Sequence only", "assumes event 4 is its cancel ack"),
        NO_DEDUP("No dedup", "books a replayed execution again");

        public final String label;
        public final String rule;

        Gateway(String label, String rule) {
            this.label = label;
            this.rule = rule;
        }
    }

    private Ledger() {}

    /** Checks a complete session; returns null when valid, otherwise the reason. */
    public static String check(List<int[]> events) {
        if (events.isEmpty() || events.get(0)[0] != 3) {
            return "expected an acceptance or rejection at sequence 3";
        }
        int[] first = events.get(0);
        if (first[1] == REJECT) {
            return first[3] == 0 && events.size() == 1 ? null : "rejection must have zero quantity and end the session";
        }
        if (first[1] != ACCEPT || first[2] == 0 || first[3] == 0) {
            return "invalid order acceptance";
        }
        String state = "live";
        int[] terminal = null;
        for (int i = 1; i < events.size(); i++) {
            int[] e = events.get(i);
            if (e[2] != first[2]) {
                return "event for a different order";
            }
            switch (state) {
                case "live" -> {
                    if (e[0] != 4 || (e[1] != FILL && e[1] != CANCELED) || e[3] != first[3]) {
                        return "expected a full fill or cancellation at sequence 4";
                    }
                    terminal = e;
                    state = e[1] == FILL ? "await rejection" : "closed";
                }
                case "await rejection" -> {
                    if (e[0] != 5 || e[1] != TOO_LATE || e[3] != 0) {
                        return "expected a too-late cancel rejection at sequence 5";
                    }
                    state = "closed";
                }
                case "closed" -> {
                    if (!java.util.Arrays.equals(e, terminal)) {
                        return "unexpected event after closure";
                    }
                    state = "replayed";
                }
                default -> {
                    return "unexpected event after replay";
                }
            }
        }
        if (state.equals("live") || state.equals("await rejection")) {
            return "truncated session while " + state;
        }
        return null;
    }

    /** Position in shares booked by one gateway. Call {@link #check} first. */
    public static int position(List<int[]> events, Gateway g) {
        int shares = 0;
        Set<Long> seen = new HashSet<>();
        for (int[] e : events) {
            int seq = e[0];
            int kind = e[1];
            if (g == Gateway.SEQUENCE_ONLY && seq == 4) {
                continue;
            }
            long key = (long) e[2] << 8 | seq;
            if (kind == FILL && (g == Gateway.NO_DEDUP || !seen.contains(key))) {
                seen.add(key);
                shares += e[3];
            }
        }
        return shares;
    }

    public static String describe(int[] e) {
        String what = switch (e[1]) {
            case ACCEPT -> "ACCEPTED";
            case FILL -> "EXECUTED";
            case CANCELED -> "CANCELED";
            case TOO_LATE -> "CANCEL TOO LATE";
            case REJECT -> "REJECTED";
            default -> "UNKNOWN";
        };
        return String.format("#%d %c %s order %d qty %d", e[0], (char) e[1], what, e[2], e[3]);
    }
}
