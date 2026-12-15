package proteus;

/**
 * Public, dependency-free entry point for independent comparisons.
 *
 * <p>{@code new Race(cancelFirst)} selects the venue image (cancel priority when true, fill
 * priority when false). {@link #run} builds the same {@link Session} the game builds, runs it to
 * completion with no clock budget and returns the 3,941 combined pad masks for clocks -814
 * through +3126 relative to ARMED. Every call resets and reprograms both chips, so calls are
 * independent and may repeat in any order.
 */
public final class Race {
    private final Netlist net;
    private final byte[] venue;
    private final byte[] racer;
    public final boolean cancelFirst;

    public Race(boolean cancelFirst) {
        this.cancelFirst = cancelFirst;
        this.net = Netlist.builtin();
        this.venue = Programs.venue(cancelFirst);
        this.racer = Programs.racer();
    }

    /** The session the game would run for these settings. */
    public Session session(int offset, boolean replay) {
        return new Session(net, venue, racer, offset, replay);
    }

    /**
     * @param offset cancel arrival minus match arrival in clocks, -16..16 (negative: cancel first)
     * @param replay true sends {@code R}, which repeats event 4 at the end of the session
     */
    public int[] run(int offset, boolean replay) {
        Session s = session(offset, replay);
        s.runToEnd();
        return s.window();
    }
}
