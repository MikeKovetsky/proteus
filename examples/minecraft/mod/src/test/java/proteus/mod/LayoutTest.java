package proteus.mod;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashSet;
import java.util.Set;
import org.junit.jupiter.api.Test;
import proteus.Netlist;

/** Every managed block has its own position, inside the region that a build checks. */
class LayoutTest {
    private static long key(int x, int y, int z) {
        return ((long) x << 40) ^ ((long) y << 20) ^ (z & 0xfffff);
    }

    private static void put(Set<Long> seen, int x, int y, int z) {
        assertTrue(x >= Layout.MIN_X && x <= Layout.MAX_X && z >= Layout.MIN_Z && z <= Layout.MAX_Z && y >= 0 && y < Layout.HEIGHT,
                "outside region: " + x + " " + y + " " + z);
        assertTrue(seen.add(key(x, y, z)), "collision at " + x + " " + y + " " + z);
    }

    @Test
    void managedBlocksAreUniqueAndInsideTheSite() {
        Netlist net = Netlist.builtin();
        Layout layout = new Layout(net);
        assertEquals(6311, layout.gates);
        assertEquals(2114, layout.flops);
        Set<Long> seen = new HashSet<>();
        for (int chip = 0; chip < 2; chip++) {
            for (int i = 0; i < layout.cells(); i++) {
                int[] p = layout.cell(chip, i);
                put(seen, p[0], 0, p[1]);
                assertTrue(p[1] >= Layout.DIE_Z0 && p[1] <= Layout.DIE_Z1 && p[1] != Layout.SEAM_Z);
                assertTrue(chip == Layout.VENUE ? p[0] >= Layout.INNER : p[0] <= -Layout.INNER);
            }
            for (int macro = 0; macro < 2; macro++) {
                for (int row = 0; row < 512; row++) {
                    int[] p = Layout.memory(chip, macro, row);
                    put(seen, p[0], p[1], p[2]);
                }
            }
            for (int group = 0; group < 3; group++) {
                for (int bit = 0; bit < 8; bit++) {
                    int[] p = Layout.pad(chip, group, bit);
                    put(seen, p[0], p[1], p[2]);
                }
            }
        }
        for (int bit = 0; bit < 8; bit++) {
            for (int x = -Layout.FLOOR; x <= Layout.FLOOR; x++) {
                put(seen, x, 0, Layout.laneZ(bit));
            }
        }
        for (int color = 0; color < 3; color++) {
            for (int y = 1; y <= Layout.LAMP_HEIGHT; y++) {
                for (int dx = -1; dx <= 1; dx++) {
                    for (int dz = -1; dz <= 1; dz++) {
                        put(seen, Layout.lampCenterX(color) + dx, y, Layout.LAMP_Z + dz);
                    }
                }
            }
        }
        for (int x : Layout.CONTROL_X) {
            put(seen, x, Layout.CONTROL_Y, Layout.DESK_Z);
        }
        put(seen, Layout.DIAL_X, Layout.CONTROL_Y, Layout.DESK_Z);
        assertEquals(2 * (8425 + 1024 + 24) + 8 * 43 + 108 + 7, seen.size());
    }

    @Test
    void deeperLogicSitsCloserToThePads() {
        Netlist net = Netlist.builtin();
        Layout layout = new Layout(net);
        int[] depth = net.gateDepths();
        int shallow = 0;
        int deep = 0;
        for (int g = 0; g < layout.gates; g++) {
            if (depth[g] == 1) {
                shallow = Math.max(shallow, Math.abs(layout.cell(Layout.VENUE, g)[0]));
            }
        }
        deep = Integer.MAX_VALUE;
        for (int g = 0; g < layout.gates; g++) {
            if (depth[g] == 34) {
                deep = Math.min(deep, Math.abs(layout.cell(Layout.VENUE, g)[0]));
            }
        }
        assertTrue(deep < shallow);
    }
}
