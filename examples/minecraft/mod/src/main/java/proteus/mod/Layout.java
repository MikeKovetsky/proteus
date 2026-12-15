package proteus.mod;

import java.util.Arrays;
import java.util.Comparator;
import java.util.stream.IntStream;
import proteus.Netlist;

/**
 * Pure geometry of the installation, relative to the origin on the trading floor (x east, z south,
 * y=0 is the first layer above the superflat ground). No Minecraft types.
 *
 * <pre>
 *   z=-50   [ racer SRAM walls ]                         [ venue SRAM walls ]
 *   z=-46   +--- race generator die ---+  trading floor  +------ venue die ------+
 *           | logic, depth grows  -->  | board  (z=-36)  |  <--  depth grows     |
 *           |                          | lamps  (z=-13)  |                       |
 *   z=0..14 |                     pads | lanes P0..P7    | pads                  |
 *   z=23    |========= clock seam =====|                 |===== clock seam ======|
 *   z=24..46| registers                | desk   (z=29)   |            registers  |
 *           x=-114            x=-23    x=-21  ...  x=21  x=23                x=114
 * </pre>
 */
public final class Layout {
    public static final int VENUE = 0;
    public static final int RACER = 1;
    public static final String[] CHIP_NAMES = {"VENUE", "RACE GENERATOR"};

    public static final int DIE_W = 92;
    public static final int LOGIC_ROWS = 69;
    public static final int FLOP_ROWS = 23;
    public static final int DIE_Z0 = -46;
    public static final int SEAM_Z = DIE_Z0 + LOGIC_ROWS;
    public static final int FLOP_Z0 = SEAM_Z + 1;
    public static final int DIE_Z1 = FLOP_Z0 + FLOP_ROWS - 1;
    public static final int OUTER = 114;
    public static final int INNER = 23;
    public static final int FLOOR = 21;
    public static final int PAD_X = 22;

    public static final int MEM_Z = -50;
    public static final int MEM_COLS = 32;
    public static final int MEM_LEVELS = 16;

    public static final int BOARD_Z = -36;
    public static final int LAMP_Z = -13;
    public static final int DESK_Z = 29;
    public static final int DECK_Z0 = 27;
    public static final int DECK_Z1 = 36;
    public static final int DECK_X = 10;
    public static final int MARKER_Z = 38;

    /** Region that must be empty (above the ground) for a first build. */
    public static final int MIN_X = -118;
    public static final int MAX_X = 118;
    public static final int MIN_Z = -54;
    public static final int MAX_Z = 50;
    public static final int HEIGHT = 36;

    public static final int[] CONTROL_X = {0, -1, 1, -4, -2, 2};
    public static final int DIAL_X = -3;
    public static final int CONTROL_Y = 3;

    public final int gates;
    public final int flops;
    /** Logic slot of each gate: gates sorted by logic depth, then netlist order. */
    private final int[] gateSlot;

    public Layout(Netlist net) {
        gates = net.gateCount();
        flops = net.flopCount();
        if (gates > DIE_W * LOGIC_ROWS || flops > DIE_W * FLOP_ROWS) {
            throw new IllegalArgumentException("netlist does not fit the die");
        }
        int[] depth = net.gateDepths();
        Integer[] order = IntStream.range(0, gates).boxed().toArray(Integer[]::new);
        Arrays.sort(order, Comparator.<Integer>comparingInt(g -> depth[g]).thenComparingInt(g -> g));
        gateSlot = new int[gates];
        for (int s = 0; s < gates; s++) {
            gateSlot[order[s]] = s;
        }
    }

    public int cells() {
        return gates + flops;
    }

    /** x of a die column counted from the chip's outer edge. */
    public static int dieX(int chip, int column) {
        return chip == VENUE ? OUTER - column : -OUTER + column;
    }

    /** {x, z} of cell {@code i}: gates first (netlist order), then flops (rising, then falling). */
    public int[] cell(int chip, int i) {
        if (i < gates) {
            int s = gateSlot[i];
            int col = s / LOGIC_ROWS;
            int row = s % LOGIC_ROWS;
            if ((col & 1) == 1) {
                row = LOGIC_ROWS - 1 - row;
            }
            return new int[] {dieX(chip, col), DIE_Z0 + row};
        }
        int s = i - gates;
        int col = s / FLOP_ROWS;
        int row = s % FLOP_ROWS;
        if ((col & 1) == 1) {
            row = FLOP_ROWS - 1 - row;
        }
        return new int[] {dieX(chip, col), FLOP_Z0 + row};
    }

    /** {x, y, z} of an SRAM row. Each macro is a 32 x 16 wall; row r sits at column r%32, level r/32. */
    public static int[] memory(int chip, int macro, int row) {
        return new int[] {memoryX0(chip, macro) + row % MEM_COLS, 1 + row / MEM_COLS, MEM_Z};
    }

    public static int memoryX0(int chip, int macro) {
        int x0 = macro == 0 ? 34 : 72;
        return chip == VENUE ? x0 : -x0 - MEM_COLS + 1;
    }

    /** Pads on the die's inner edge: group 0 ui_in, 1 uo_out, 2 uio (P0..P7). */
    public static int[] pad(int chip, int group, int bit) {
        int z = switch (group) {
            case 0 -> -40 + 2 * bit;
            case 1 -> -22 + 2 * bit;
            default -> laneZ(bit);
        };
        return new int[] {chip == VENUE ? PAD_X : -PAD_X, 0, z};
    }

    public static int laneZ(int bit) {
        return 2 * bit;
    }

    /** Verdict lamp towers: 0 FILLED (x -8..-6), 1 CANCELED (6..8), 2 ARMED (-1..1). */
    public static int lampCenterX(int color) {
        return switch (color) {
            case 0 -> -7;
            case 1 -> 7;
            default -> 0;
        };
    }

    public static final int LAMP_HEIGHT = 4;
}
