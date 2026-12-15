package proteus;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.util.Arrays;

/**
 * The complete generic gate-level netlist of the Proteus Tiny Tapeout top.
 *
 * <p>The resource holds four big-endian int arrays: gates (5 ints each: op, out, a, b, select),
 * rising-edge flops, falling-edge flops (5 ints each: q, d, reset_n, reset value, enable) and the
 * 216 port wires of the two 512x32 SRAM macros. Gates are stored in evaluation order. Instances
 * are immutable and shared by every {@link Chip}.
 */
public final class Netlist {
    public static final String[] OP_NAMES = {"AND", "NAND", "ANDNOT", "OR", "NOR", "ORNOT", "XOR", "XNOR", "NOT", "MUX"};
    public static final int OPS = OP_NAMES.length;

    final int[] gates;
    final int[] pos;
    final int[] neg;
    final int[][] memports = new int[2][];
    final int wires;

    private static Netlist builtin;

    Netlist(int[] gates, int[] pos, int[] neg, int[] ports) {
        if (gates.length % 5 != 0 || pos.length % 5 != 0 || neg.length % 5 != 0 || ports.length != 216) {
            throw new IllegalArgumentException("malformed netlist");
        }
        this.gates = gates;
        this.pos = pos;
        this.neg = neg;
        for (int i = 0; i < 2; i++) {
            memports[i] = Arrays.copyOfRange(ports, 108 * i, 108 * (i + 1));
        }
        int max = 44;
        for (int[] a : new int[][] {gates, pos, neg, ports}) {
            for (int v : a) {
                max = Math.max(max, v);
            }
        }
        for (int i = 0; i < gates.length; i += 5) {
            if (gates[i] < 0 || gates[i] >= OPS) {
                throw new IllegalArgumentException("unknown gate op " + gates[i]);
            }
        }
        wires = Math.max(16384, max + 1);
    }

    public static Netlist read(InputStream in) throws IOException {
        DataInputStream f = new DataInputStream(in);
        return new Netlist(array(f), array(f), array(f), array(f));
    }

    private static int[] array(DataInputStream f) throws IOException {
        int n = f.readInt();
        if (n < 0 || n > 1 << 20) {
            throw new IOException("bad array length " + n);
        }
        int[] a = new int[n];
        for (int i = 0; i < n; i++) {
            a[i] = f.readInt();
        }
        return a;
    }

    /** The netlist shipped as the classpath resource {@code /proteus/circuit}. */
    public static synchronized Netlist builtin() {
        if (builtin == null) {
            try (InputStream in = Netlist.class.getResourceAsStream("/proteus/circuit")) {
                if (in == null) {
                    throw new IllegalStateException("missing resource /proteus/circuit");
                }
                builtin = read(in);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
        return builtin;
    }

    public int gateCount() {
        return gates.length / 5;
    }

    public int flopCount() {
        return (pos.length + neg.length) / 5;
    }

    public int risingFlops() {
        return pos.length / 5;
    }

    public int gateOp(int gate) {
        return gates[5 * gate];
    }

    public int gateOutput(int gate) {
        return gates[5 * gate + 1];
    }

    /** Output wire of flop {@code i}; rising-edge flops come first. */
    public int flopOutput(int i) {
        int r = pos.length / 5;
        return i < r ? pos[5 * i] : neg[5 * (i - r)];
    }

    public boolean flopRising(int i) {
        return i < pos.length / 5;
    }

    /** Logic depth of every gate (1 for gates fed only by flops, pins or constants). */
    public int[] gateDepths() {
        int[] depthOfWire = new int[wires];
        int[] out = new int[gateCount()];
        for (int i = 0, g = 0; i < gates.length; i += 5, g++) {
            int op = gates[i];
            int d = depthOfWire[gates[i + 2]];
            if (op != 8) {
                d = Math.max(d, depthOfWire[gates[i + 3]]);
            }
            if (op == 9) {
                d = Math.max(d, depthOfWire[gates[i + 4]]);
            }
            out[g] = d + 1;
            depthOfWire[gates[i + 1]] = d + 1;
        }
        return out;
    }
}
