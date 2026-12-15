package proteus;

/**
 * Incremental 8N1 receiver for the venue's P7 event stream: 20 clocks per bit, LSB first.
 * Feed one pad level per clock. The receiver locks to each start edge and samples mid-bit.
 */
public final class UartDecoder {
    public static final int BIT = 20;
    public static final int NONE = -1;
    public static final int FRAMING_ERROR = -2;

    private int prev = 1;
    private int count = -1;
    private int value;
    private int errors;

    /** Returns the received byte, {@link #NONE}, or {@link #FRAMING_ERROR}. */
    public int feed(int level) {
        level &= 1;
        int out = NONE;
        if (count < 0) {
            if (prev == 1 && level == 0) {
                count = 0;
                value = 0;
            }
        } else {
            count++;
            int half = BIT / 2;
            if (count == half && level != 0) {
                count = -1; // glitch, not a start bit
            } else if (count > half && (count - half) % BIT == 0) {
                int bit = (count - half) / BIT; // 1..8 data, 9 stop
                if (bit <= 8) {
                    value |= level << (bit - 1);
                } else {
                    if (level == 1) {
                        out = value;
                    } else {
                        errors++;
                        out = FRAMING_ERROR;
                    }
                    count = -1;
                }
            }
        }
        prev = level;
        return out;
    }

    /** True while a frame is being received. */
    public boolean busy() {
        return count >= 0;
    }

    /** Bit index (0 start, 1..8 data, 9 stop) currently on the wire while busy. */
    public int bitOnWire() {
        return count < 0 ? -1 : count / BIT;
    }

    public int errors() {
        return errors;
    }
}
