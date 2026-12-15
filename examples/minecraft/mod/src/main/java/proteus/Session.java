package proteus;

/**
 * One complete two-chip race, advanced one clock at a time.
 *
 * <p>This is the only simulation path: the game calls {@link #advance} with a per-tick budget and
 * {@link Race} calls it with no budget. Both chips are reset and programmed through the nibble
 * port (venue first, then the race generator, each clocked on its own). From then on every clock
 * is paired: the generator's P0/P1 drive the venue's inputs and the venue's P2 (ARMED) drives the
 * generator, using the levels each chip settled on the previous clock. The generator receives its
 * schedule byte, the venue receives {@code O|R, 7, 100}, the venue arms, and the session records
 * 814 clocks before ARMED rose through 3126 clocks after.
 */
public final class Session {
    public enum Phase {
        LOAD_VENUE("Programming the venue chip"),
        LOAD_RACER("Programming the race generator"),
        SCHEDULE("Sending the schedule byte"),
        ORDER("Sending the 100-share buy"),
        ARMING("Venue accepts and arms"),
        RACE("Race and event stream"),
        DONE("Done"),
        FAILED("Driver error");

        public final String label;

        Phase(String label) {
            this.label = label;
        }
    }

    public static final int BEFORE = 814;
    public static final int AFTER = 3126;
    public static final int WINDOW = BEFORE + AFTER + 1;
    public static final int ORDER_ID = 7;
    public static final int QUANTITY = 100;
    static final int ARM_LIMIT = 1500;
    static final int VENUE_OE = 156;
    static final int RACER_OE = 3;

    public final Chip venue;
    public final Chip racer;
    public final int offset;
    public final boolean replay;
    private final byte[] venueImage;
    private final byte[] racerImage;
    private final int[] order;

    private Phase phase = Phase.LOAD_VENUE;
    private int sub;
    private final int[] trace = new int[26 + 30 + ARM_LIMIT + AFTER];
    private int traceLength;
    private int orderStart = -1;
    private int armStart = -1;
    private int arm = -1;
    private int last;
    private String error;

    public Session(Netlist net, byte[] venueImage, byte[] racerImage, int offset, boolean replay) {
        if (offset < -16 || offset > 16) {
            throw new IllegalArgumentException("offset must be in -16..16, got " + offset);
        }
        this.venue = new Chip(net);
        this.racer = new Chip(net);
        this.venueImage = venueImage.clone();
        this.racerImage = racerImage.clone();
        this.offset = offset;
        this.replay = replay;
        this.order = new int[] {replay ? 'R' : 'O', ORDER_ID, QUANTITY};
    }

    /** Runs at most {@code budget} clocks; returns how many ran. */
    public int advance(int budget) {
        int n = 0;
        while (n < budget && step()) {
            n++;
        }
        return n;
    }

    public void runToEnd() {
        while (step()) {
            // one clock per call
        }
        if (phase == Phase.FAILED) {
            throw new IllegalStateException(error);
        }
    }

    /** Runs one clock. Returns false once the session is done or failed. */
    public boolean step() {
        try {
            switch (phase) {
                case LOAD_VENUE -> load(venue, venueImage, Phase.LOAD_RACER);
                case LOAD_RACER -> load(racer, racerImage, Phase.SCHEDULE);
                case SCHEDULE -> {
                    int i = sub++;
                    if (i < 10) {
                        send(racer, offset + 16, i);
                    } else {
                        pulse();
                    }
                    if (sub == 26) {
                        next(Phase.ORDER);
                        orderStart = traceLength;
                    }
                }
                case ORDER -> {
                    int i = sub++;
                    send(venue, order[i / 10], i % 10);
                    if (sub == 30) {
                        next(Phase.ARMING);
                        armStart = traceLength;
                    }
                }
                case ARMING -> {
                    pulse();
                    int count = traceLength - armStart;
                    if (count >= ARM_LIMIT) {
                        fail("venue never armed");
                    } else if ((venue.levels & 4) != 0) {
                        if (count < BEFORE + 1) {
                            fail("venue armed after only " + count + " clocks");
                        } else {
                            arm = traceLength - 1;
                            next(Phase.RACE);
                        }
                    }
                }
                case RACE -> {
                    pulse();
                    if (++sub == AFTER) {
                        next(Phase.DONE);
                    }
                }
                default -> {
                    return false;
                }
            }
        } catch (IllegalStateException e) {
            fail(e.getMessage());
        }
        return true;
    }

    private void next(Phase p) {
        phase = p;
        sub = 0;
    }

    private void fail(String why) {
        error = why;
        phase = Phase.FAILED;
    }

    private void load(Chip c, byte[] image, Phase then) {
        int i = sub++;
        if (i < 12) {
            if (i == 0) {
                c.w[Chip.RST_N] = 0;
                c.wr = 0;
                c.ui = 32;
            }
            c.clock(0);
        } else if (i < 24) {
            if (i == 12) {
                c.w[Chip.RST_N] = 1;
            }
            c.clock(0);
        } else {
            int j = i - 24;
            int n = image.length * 10;
            if (j < n) {
                int k = j % 10;
                if (k % 5 == 0) {
                    int b = image[j / 10] & 255;
                    c.ui = c.wr | 32 | ((b >>> (k / 5 * 4)) & 15);
                    c.clock(0);
                    c.wr ^= 64;
                    c.ui ^= 64;
                } else {
                    c.clock(0);
                }
            } else {
                c.clock(0);
                if (j == n + 599) {
                    if ((c.host & 192) != 64) {
                        throw new IllegalStateException("load status " + c.host);
                    }
                    next(then);
                }
            }
        }
        last = c.levels;
    }

    private void send(Chip c, int v, int k) {
        if (k % 5 == 0) {
            c.ui = c.wr | ((v >>> (k / 5 * 4)) & 15);
            pulse();
            c.wr ^= 64;
            c.ui ^= 64;
        } else {
            pulse();
        }
    }

    private void pulse() {
        int req = racer.levels & 3;
        int armed = venue.levels & 4;
        int result = venue.clock(req) | racer.clock(armed);
        if ((venue.host & 192) != 64 || (racer.host & 192) != 64 || venue.oe != VENUE_OE || racer.oe != RACER_OE) {
            throw new IllegalStateException("driver error: venue status " + venue.host + " oe " + venue.oe
                    + ", generator status " + racer.host + " oe " + racer.oe);
        }
        trace[traceLength++] = result;
        last = result;
    }

    public Phase phase() {
        return phase;
    }

    public boolean finished() {
        return phase == Phase.DONE || phase == Phase.FAILED;
    }

    public String error() {
        return error;
    }

    /** Fraction of the current phase completed, for progress bars. */
    public float phaseProgress() {
        return switch (phase) {
            case LOAD_VENUE -> sub / (float) (24 + venueImage.length * 10 + 600);
            case LOAD_RACER -> sub / (float) (24 + racerImage.length * 10 + 600);
            case SCHEDULE -> sub / 26f;
            case ORDER -> sub / 30f;
            case ARMING -> Math.min(1f, (traceLength - armStart) / (float) (BEFORE + 1));
            case RACE -> sub / (float) AFTER;
            default -> 1f;
        };
    }

    /** Clocks completed inside the current phase. */
    public int phaseClock() {
        return sub;
    }

    /** Pad levels after the last clock (the loading chip's alone while programming). */
    public int lastLevels() {
        return last;
    }

    /** Number of paired clocks so far; {@link #traceAt} reads them. */
    public int traceLength() {
        return traceLength;
    }

    public int traceAt(int i) {
        return trace[i];
    }

    /** Trace index of the first clock after the order bytes were sent, or -1. */
    public int orderStart() {
        return orderStart;
    }

    /** Trace index of the clock on which ARMED rose, or -1 before arming. */
    public int armIndex() {
        return arm;
    }

    /** Clock relative to ARMED of the last paired clock, or Integer.MIN_VALUE before arming. */
    public int time() {
        return arm < 0 ? Integer.MIN_VALUE : traceLength - 1 - arm;
    }

    /** Combined pad levels from clock -814 through +3126 relative to ARMED. */
    public int[] window() {
        if (phase != Phase.DONE) {
            throw new IllegalStateException("session not finished: " + phase + (error == null ? "" : " " + error));
        }
        int[] out = new int[WINDOW];
        System.arraycopy(trace, arm - BEFORE, out, 0, WINDOW);
        return out;
    }
}
