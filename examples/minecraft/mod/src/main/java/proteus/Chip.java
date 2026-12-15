package proteus;

/**
 * One Proteus chip: the whole netlist evaluated two-valued, both phases of the clock, and the two
 * functional SRAM macros. Pin wires follow the Tiny Tapeout top: ui_in 2..9, uo_out 10..17,
 * uio_in 18..25, uio_out 26..33, uio_oe 34..41, ena 42, rst_n 44.
 */
public final class Chip {
    static final int UI = 2;
    static final int UO = 10;
    static final int UIO_IN = 18;
    static final int UIO_OUT = 26;
    static final int UIO_OE = 34;
    static final int ENA = 42;
    static final int RST_N = 44;

    public final Netlist net;
    final int[] w;
    private final int[] todo;
    final int[][] sram = new int[2][512];

    /** Host drive of ui_in: write strobe (bit 6), program port (bit 5) and nibble. */
    int wr;
    int ui = 32;
    /** Pad levels after the last clock: uio_out masked by uio_oe. */
    int levels;
    int oe;
    /** uo_out, the host status byte. */
    int host;
    long clocks;
    /** SRAM row addressed on the last enabled clock, or -1. */
    int lastRow = -1;
    boolean lastWrite;

    public Chip(Netlist net) {
        this.net = net;
        w = new int[net.wires];
        todo = new int[Math.max(net.pos.length, net.neg.length) / 5 + 1];
        w[1] = 1;
        w[ENA] = 1;
    }

    private void comb() {
        final int[] g = net.gates;
        final int[] b = w;
        for (int i = 0; i < g.length; i += 5) {
            int a = b[g[i + 2]];
            int d = b[g[i + 3]];
            b[g[i + 1]] = switch (g[i]) {
                case 0 -> a & d;
                case 1 -> 1 ^ (a & d);
                case 2 -> a & (1 ^ d);
                case 3 -> a | d;
                case 4 -> 1 ^ (a | d);
                case 5 -> a | (1 ^ d);
                case 6 -> a ^ d;
                case 7 -> 1 ^ (a ^ d);
                case 8 -> 1 ^ a;
                case 9 -> b[g[i + 4]] == 0 ? a : d;
                default -> throw new AssertionError();
            };
        }
    }

    private void sample(int[] f) {
        for (int i = 0, j = 0; i < f.length; i += 5, j++) {
            todo[j] = w[f[i + 2]] == 0 ? f[i + 3] : w[f[i + 4]] == 1 ? w[f[i + 1]] : w[f[i]];
        }
    }

    private void advance(int[] f) {
        for (int i = 0, j = 0; i < f.length; i += 5, j++) {
            w[f[i]] = todo[j];
        }
    }

    private int get(int[] ports, int off, int count) {
        int v = 0;
        for (int i = 0; i < count; i++) {
            v |= w[ports[off + i]] << i;
        }
        return v;
    }

    private void ram(int k) {
        int[] p = net.memports[k];
        if (w[p[0]] == 0) {
            return;
        }
        int a = get(p, 3, 9);
        lastRow = a;
        lastWrite = w[p[2]] != 0;
        if (lastWrite) {
            int d = get(p, 12, 32);
            int mask = get(p, 44, 32);
            sram[k][a] = (sram[k][a] & ~mask) | (d & mask);
        }
        if (w[p[1]] != 0) {
            for (int i = 0; i < 32; i++) {
                w[p[76 + i]] = (sram[k][a] >>> i) & 1;
            }
        }
    }

    private int get8(int p) {
        int v = 0;
        for (int i = 0; i < 8; i++) {
            v |= w[p + i] << i;
        }
        return v;
    }

    private void set8(int p, int v) {
        for (int i = 0; i < 8; i++) {
            w[p + i] = (v >>> i) & 1;
        }
    }

    /** One full clock with {@code requests} driven on the uio inputs; returns the new pad levels. */
    public int clock(int requests) {
        clocks++;
        lastRow = -1;
        set8(UI, ui);
        set8(UIO_IN, requests | levels);
        comb();
        sample(net.pos);
        ram(0);
        ram(1);
        advance(net.pos);
        comb();
        oe = get8(UIO_OE);
        levels = get8(UIO_OUT) & oe;
        host = get8(UO);
        set8(UIO_IN, requests | levels);
        sample(net.neg);
        advance(net.neg);
        return levels;
    }

    public int levels() {
        return levels;
    }

    public int outputEnables() {
        return oe;
    }

    public int hostStatus() {
        return host;
    }

    public int hostInput() {
        return ui;
    }

    public long clocks() {
        return clocks;
    }

    public int wire(int index) {
        return w[index];
    }

    public boolean resetAsserted() {
        return w[RST_N] == 0;
    }

    /** Last SRAM row touched by the clock just run, or -1. */
    public int lastRow() {
        return lastRow;
    }

    public boolean lastRowWritten() {
        return lastWrite;
    }

    /** 64-bit table entry: macro 0 is word A (low half), macro 1 word B. */
    public long entry(int row) {
        return (sram[0][row] & 0xffffffffL) | ((long) sram[1][row] << 32);
    }

    public int word(int macro, int row) {
        return sram[macro][row];
    }
}
