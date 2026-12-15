// SPDX-License-Identifier: Apache-2.0
package proteus.mod;

import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;

/** World-space lettering and illuminated chip frames, visible from the overview camera. */
final class Marquee {
    private Marquee() {}

    // Five pixels per row. Physical blocks keep the titles visible beyond entity tracking range.
    private static int[] glyph(char letter) {
        return switch (letter) {
            case 'A' -> new int[]{14, 17, 17, 31, 17, 17, 17};
            case 'C' -> new int[]{15, 16, 16, 16, 16, 16, 15};
            case 'E' -> new int[]{31, 16, 16, 30, 16, 16, 31};
            case 'N' -> new int[]{17, 25, 25, 21, 19, 19, 17};
            case 'O' -> new int[]{14, 17, 17, 17, 17, 17, 14};
            case 'P' -> new int[]{30, 17, 17, 30, 16, 16, 16};
            case 'R' -> new int[]{30, 17, 17, 30, 20, 18, 17};
            case 'S' -> new int[]{15, 16, 16, 14, 1, 1, 30};
            case 'T' -> new int[]{31, 4, 4, 4, 4, 4, 4};
            case 'U' -> new int[]{17, 17, 17, 17, 17, 17, 14};
            case 'V' -> new int[]{17, 17, 17, 17, 17, 10, 4};
            default -> throw new IllegalArgumentException("Unknown letter " + letter);
        };
    }

    static void place(Installation site, Installation.Plan plan) {
        sign(site, plan, "PROTEUS", 0, 19, Layout.BOARD_Z, 1, Blocks.STAINED_GLASS.yellow());
        for (int chip = 0; chip < 2; chip++) {
            boolean venue = chip == Layout.VENUE;
            int center = venue ? 68 : -68;
            Block glass = venue ? Blocks.STAINED_GLASS.lightBlue() : Blocks.STAINED_GLASS.orange();
            Block trim = venue ? Blocks.CONCRETE.lightBlue() : Blocks.CONCRETE.orange();
            sign(site, plan, venue ? "VENUE" : "RACER", center, 20, Layout.MEM_Z, 2, glass);
            // An illuminated clock seam between combinational logic and the registers.
            for (int col = 0; col < Layout.DIE_W; col++) {
                int x = Layout.dieX(chip, col);
                plan.put(site.at(x, 0, Layout.SEAM_Z), col % 6 == 0 ? Blocks.SEA_LANTERN : trim);
                plan.put(site.at(x, 0, Layout.DIE_Z1 + 2), col % 4 < 2 ? Blocks.OCHRE_FROGLIGHT : Blocks.POLISHED_BLACKSTONE);
                if (col % 4 < 2) plan.put(site.at(x, 0, Layout.DIE_Z1 + 3), Blocks.GOLD_BLOCK);
            }
            for (int col : new int[]{-1, Layout.DIE_W}) {
                int x = Layout.dieX(chip, col);
                for (int z = Layout.DIE_Z0 - 1; z <= Layout.DIE_Z1 + 1; z++) {
                    if ((z & 3) == 0) plan.put(site.at(x, 0, z), Blocks.SEA_LANTERN);
                }
                for (int z : new int[]{Layout.DIE_Z0 - 1, Layout.DIE_Z1 + 1}) {
                    for (int y = 1; y <= 7; y++) {
                        plan.put(site.at(x, y, z), y == 1 || y == 6 ? Blocks.SEA_LANTERN : glass);
                    }
                }
            }
        }
    }

    private static void sign(Installation site, Installation.Plan plan, String text,
                             int cx, int bottom, int z, int scale, Block glass) {
        int width = (6 * text.length() - 1) * scale;
        int left = cx - width / 2;
        int top = bottom + 7 * scale;
        for (int x = left - 2; x < left + width + 2; x++) {
            for (int y = bottom - 2; y <= top + 1; y++) {
                boolean rim = y == top + 1 || y == bottom - 2;
                plan.put(site.at(x, y, z), rim ? Blocks.POLISHED_DEEPSLATE : Blocks.CONCRETE.black());
                if (rim && (x < left + 4 || x >= left + width - 4))
                    plan.put(site.at(x, y, z + 1), glass);
            }
        }
        for (int i = 0; i < text.length(); i++) {
            int[] bits = glyph(text.charAt(i));
            for (int y = 0; y < 7 * scale; y++) {
                for (int x = 0; x < 5 * scale; x++) {
                    if ((bits[y / scale] & (16 >> (x / scale))) == 0) continue;
                    int px = left + 6 * scale * i + x;
                    plan.put(site.at(px, top - 1 - y, z + 1), Blocks.SEA_LANTERN);
                    plan.put(site.at(px, top - 1 - y, z + 2), glass);
                }
            }
        }
    }
}
