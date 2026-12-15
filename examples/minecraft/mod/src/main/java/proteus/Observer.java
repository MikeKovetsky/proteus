package proteus;

import java.util.ArrayList;
import java.util.List;

/**
 * Reads a session's actual pad levels as they are produced: decodes the P7 event stream into
 * four-byte events and timestamps the request and verdict edges relative to ARMED. Everything the
 * game shows about a race comes from here.
 */
public final class Observer {
    public static final int MATCH = 1;
    public static final int CANCEL = 2;
    public static final int ARMED = 4;
    public static final int FILLED = 8;
    public static final int CANCELED = 16;
    public static final int TX = 128;

    private final UartDecoder uart = new UartDecoder();
    private final List<Integer> bytes = new ArrayList<>();
    private final List<int[]> events = new ArrayList<>();
    private int cursor = -1;
    private int prevLevels;
    public int matchAt = Integer.MIN_VALUE;
    public int cancelAt = Integer.MIN_VALUE;
    public int filledAt = Integer.MIN_VALUE;
    public int canceledAt = Integer.MIN_VALUE;
    public int framingErrors;

    /** Consumes every paired clock the session has produced since the last call. */
    public void feed(Session s) {
        if (s.orderStart() < 0) {
            return;
        }
        if (cursor < 0) {
            cursor = s.orderStart();
            prevLevels = cursor > 0 ? s.traceAt(cursor - 1) : 0;
        }
        int arm = s.armIndex();
        while (cursor < s.traceLength()) {
            int v = s.traceAt(cursor);
            int rise = v & ~prevLevels;
            int t = arm < 0 ? Integer.MIN_VALUE : cursor - arm;
            if (t != Integer.MIN_VALUE) {
                if ((rise & MATCH) != 0 && matchAt == Integer.MIN_VALUE) {
                    matchAt = t;
                }
                if ((rise & CANCEL) != 0 && cancelAt == Integer.MIN_VALUE) {
                    cancelAt = t;
                }
                if ((rise & FILLED) != 0 && filledAt == Integer.MIN_VALUE) {
                    filledAt = t;
                }
                if ((rise & CANCELED) != 0 && canceledAt == Integer.MIN_VALUE) {
                    canceledAt = t;
                }
            }
            int b = uart.feed((v & TX) != 0 ? 1 : 0);
            if (b == UartDecoder.FRAMING_ERROR) {
                framingErrors++;
            } else if (b >= 0) {
                bytes.add(b);
                if (bytes.size() % 4 == 0) {
                    int n = bytes.size();
                    events.add(new int[] {bytes.get(n - 4), bytes.get(n - 3), bytes.get(n - 2), bytes.get(n - 1)});
                }
            }
            prevLevels = v;
            cursor++;
        }
    }

    public List<Integer> bytes() {
        return bytes;
    }

    public List<int[]> events() {
        return events;
    }

    public boolean receiving() {
        return uart.busy();
    }

    /** Bytes of an incomplete event at the end of the stream. */
    public int pendingBytes() {
        return bytes.size() % 4;
    }

    public String verdict() {
        if (filledAt != Integer.MIN_VALUE && canceledAt == Integer.MIN_VALUE) {
            return "FILL";
        }
        if (canceledAt != Integer.MIN_VALUE && filledAt == Integer.MIN_VALUE) {
            return "CANCEL";
        }
        return filledAt == Integer.MIN_VALUE ? "NONE" : "BOTH";
    }
}
