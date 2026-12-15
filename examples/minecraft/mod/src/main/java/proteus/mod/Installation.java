package proteus.mod;

import java.util.ArrayList;
import java.util.BitSet;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import proteus.Chip;
import proteus.Netlist;

/**
 * One installation in one level: its blocks, the slot table that ties each managed block to a
 * netlist element or signal, a budgeted display sync and a budgeted integrity sweep.
 */
final class Installation {
    static final int FLAGS = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE;

    static final byte T_CELL = 0;
    static final byte T_MEM = 1;
    static final byte T_PAD = 2;
    static final byte T_LANE = 3;
    static final byte T_LAMP = 4;
    static final byte T_CONTROL = 5;
    static final byte T_DIAL = 6;

    final ServerLevel level;
    final BlockPos origin;
    final Netlist net;
    final Layout layout;

    // Slot table.
    private int slots;
    private long[] pos;
    private byte[] type;
    /** cell: chip<<16 | index; memory: chip<<12 | macro<<9 | row; pad: chip<<8 | group<<4 | bit; lane/lamp: bit/color; control: role. */
    private int[] ref;
    /** Identity: cell kind, pad group, lane, lamp color, control role, or 0. */
    private byte[] identity;
    /** Displayed value: lit 0/1, memory state 0..3, dial value; -1 unknown. */
    private int[] shown;
    private int[] cellWire;
    private int fastSlots;
    private final BitSet damaged = new BitSet();
    private int syncCursor;
    private int sweepCursor;

    Installation(ServerLevel level, BlockPos origin, Netlist net) {
        this.level = level;
        this.origin = origin;
        this.net = net;
        this.layout = new Layout(net);
        buildSlots();
    }

    BlockPos at(int x, int y, int z) {
        return origin.offset(x, y, z);
    }

    static AABB region(BlockPos origin) {
        return new AABB(origin.getX() + Layout.MIN_X, origin.getY() - 1, origin.getZ() + Layout.MIN_Z,
                origin.getX() + Layout.MAX_X + 1, origin.getY() + Layout.HEIGHT, origin.getZ() + Layout.MAX_Z + 1);
    }

    // ------------------------------------------------------------------ slots

    private void buildSlots() {
        int cells = layout.cells();
        int n = 8 * 43 + 3 * 9 * Layout.LAMP_HEIGHT + 2 * 24 + 6 + 1 + 2 * cells + 2 * 1024;
        pos = new long[n];
        type = new byte[n];
        ref = new int[n];
        identity = new byte[n];
        shown = new int[n];
        cellWire = new int[n];
        // Fast slots first: the wire between the chips, lamps, pads and controls.
        for (int bit = 0; bit < 8; bit++) {
            for (int x = -Layout.FLOOR; x <= Layout.FLOOR; x++) {
                add(T_LANE, at(x, 0, Layout.laneZ(bit)), bit, bit);
            }
        }
        for (int color = 0; color < 3; color++) {
            int cx = Layout.lampCenterX(color);
            for (int y = 1; y <= Layout.LAMP_HEIGHT; y++) {
                for (int dx = -1; dx <= 1; dx++) {
                    for (int dz = -1; dz <= 1; dz++) {
                        add(T_LAMP, at(cx + dx, y, Layout.LAMP_Z + dz), color, color);
                    }
                }
            }
        }
        for (int chip = 0; chip < 2; chip++) {
            for (int group = 0; group < 3; group++) {
                for (int bit = 0; bit < 8; bit++) {
                    int[] p = Layout.pad(chip, group, bit);
                    add(T_PAD, at(p[0], p[1], p[2]), chip << 8 | group << 4 | bit, group);
                }
            }
        }
        for (int role = 0; role < 6; role++) {
            add(T_CONTROL, at(Layout.CONTROL_X[role], Layout.CONTROL_Y, Layout.DESK_Z), role, role);
        }
        add(T_DIAL, at(Layout.DIAL_X, Layout.CONTROL_Y, Layout.DESK_Z), 0, 0);
        fastSlots = slots;
        for (int chip = 0; chip < 2; chip++) {
            for (int i = 0; i < cells; i++) {
                int[] p = layout.cell(chip, i);
                int s = add(T_CELL, at(p[0], 0, p[1]), chip << 16 | i, cellKind(i));
                cellWire[s] = i < layout.gates ? net.gateOutput(i) : net.flopOutput(i - layout.gates);
            }
            for (int macro = 0; macro < 2; macro++) {
                for (int row = 0; row < 512; row++) {
                    int[] p = Layout.memory(chip, macro, row);
                    add(T_MEM, at(p[0], p[1], p[2]), chip << 12 | macro << 9 | row, 0);
                }
            }
        }
        java.util.Arrays.fill(shown, -1);
    }

    private int add(byte t, BlockPos p, int r, int id) {
        int s = slots++;
        pos[s] = p.asLong();
        type[s] = t;
        ref[s] = r;
        identity[s] = (byte) id;
        return s;
    }

    int cellKind(int i) {
        if (i < layout.gates) {
            return net.gateOp(i);
        }
        return net.flopRising(i - layout.gates) ? 10 : 11;
    }

    /** The block state a slot should hold for display value {@code v}. */
    BlockState state(int s, int v) {
        int id = identity[s];
        return switch (type[s]) {
            case T_CELL -> ProteusBlocks.CELL.defaultBlockState().setValue(ProteusBlocks.KIND, id).setValue(ProteusBlocks.LIT, v != 0);
            case T_MEM -> ProteusBlocks.MEMORY.defaultBlockState().setValue(ProteusBlocks.STATE, Math.max(0, Math.min(3, v)));
            case T_PAD -> ProteusBlocks.PAD.defaultBlockState().setValue(ProteusBlocks.GROUP, id).setValue(ProteusBlocks.LIT, v != 0);
            case T_LANE -> ProteusBlocks.LANE_BLOCK.defaultBlockState().setValue(ProteusBlocks.LANE, id).setValue(ProteusBlocks.LIT, v != 0);
            case T_LAMP -> ProteusBlocks.LAMP.defaultBlockState().setValue(ProteusBlocks.COLOR, id).setValue(ProteusBlocks.LIT, v != 0);
            case T_CONTROL -> ProteusBlocks.CONTROL.defaultBlockState().setValue(ProteusBlocks.ROLE, id).setValue(ProteusBlocks.LIT, v != 0);
            default -> ProteusBlocks.DIAL.defaultBlockState().setValue(ProteusBlocks.VALUE, Math.max(0, Math.min(32, v)));
        };
    }

    /** True if the world block is the managed block this slot expects (any display value). */
    boolean intact(int s, BlockState st) {
        BlockState want = state(s, 0);
        if (st.getBlock() != want.getBlock()) {
            return false;
        }
        ProteusBlocks.Managed m = (ProteusBlocks.Managed) want.getBlock();
        return m.identity() == null || st.getValue(m.identity()).equals(want.getValue(m.identity()));
    }

    /** Current display value a world state carries. */
    static int valueOf(BlockState st) {
        if (st.hasProperty(ProteusBlocks.LIT)) {
            return st.getValue(ProteusBlocks.LIT) ? 1 : 0;
        }
        if (st.hasProperty(ProteusBlocks.STATE)) {
            return st.getValue(ProteusBlocks.STATE);
        }
        if (st.hasProperty(ProteusBlocks.VALUE)) {
            return st.getValue(ProteusBlocks.VALUE);
        }
        return 0;
    }

    int slotCount() {
        return slots;
    }

    // ------------------------------------------------------------------ integrity

    /** Reads every slot from the world (loading chunks if needed). Returns the damaged count. */
    int checkAll() {
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (int s = 0; s < slots; s++) {
            m.set(pos[s]);
            BlockState st = level.getBlockState(m);
            if (intact(s, st)) {
                damaged.clear(s);
                shown[s] = valueOf(st);
            } else {
                damaged.set(s);
            }
        }
        return damaged.cardinality();
    }

    /** Checks up to {@code budget} slots in loaded chunks. Returns slots newly found damaged. */
    int sweep(int budget) {
        int fresh = 0;
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (int k = 0; k < budget; k++) {
            int s = sweepCursor;
            sweepCursor = (sweepCursor + 1) % slots;
            m.set(pos[s]);
            if (!level.isLoaded(m)) {
                continue;
            }
            BlockState st = level.getBlockState(m);
            if (intact(s, st)) {
                if (damaged.get(s)) {
                    damaged.clear(s);
                    shown[s] = valueOf(st);
                }
            } else if (!damaged.get(s)) {
                damaged.set(s);
                fresh++;
            }
        }
        return fresh;
    }

    int damagedCount() {
        return damaged.cardinality();
    }

    /** Human-readable descriptions of the first few damaged slots. */
    List<String> describeDamage(int limit) {
        List<String> out = new ArrayList<>();
        for (int s = damaged.nextSetBit(0); s >= 0 && out.size() < limit; s = damaged.nextSetBit(s + 1)) {
            BlockPos p = BlockPos.of(pos[s]);
            BlockState st = level.getBlockState(p);
            out.add(describe(s) + " at " + p.getX() + " " + p.getY() + " " + p.getZ()
                    + " is " + BuiltInRegistries.BLOCK.getKey(st.getBlock()));
        }
        return out;
    }

    String describe(int s) {
        int r = ref[s];
        return switch (type[s]) {
            case T_CELL -> {
                int chip = r >>> 16;
                int i = r & 0xffff;
                String what = i < layout.gates ? Netlist.OP_NAMES[net.gateOp(i)] + " gate #" + i
                        : (net.flopRising(i - layout.gates) ? "rising" : "falling") + " register #" + (i - layout.gates);
                yield Layout.CHIP_NAMES[chip] + " " + what + " (wire " + cellWire[s] + ")";
            }
            case T_MEM -> Layout.CHIP_NAMES[r >>> 12] + " SRAM " + ((r >>> 9) & 1) + " row " + (r & 511);
            case T_PAD -> Layout.CHIP_NAMES[r >>> 8] + " pad " + new String[] {"ui", "uo", "uio"}[(r >>> 4) & 15] + "[" + (r & 15) + "]";
            case T_LANE -> "bus lane P" + r;
            case T_LAMP -> new String[] {"FILLED", "CANCELED", "ARMED"}[r] + " lamp";
            case T_CONTROL -> "desk control " + r;
            default -> "offset dial";
        };
    }

    /** Look up the physical block only on a player's click, never per simulation tick. */
    String inspect(BlockPos at, BlockState state, View view) {
        for (int s = fastSlots; s < slots; s++) {
            if (pos[s] != at.asLong() || !intact(s, state)) continue;
            boolean memory = type[s] == T_MEM;
            int chip = ref[s] >>> (memory ? 12 : 16);
            Chip source = chip == Layout.VENUE ? view.venue : view.racer;
            if (source == null) return describe(s) + "   /   idle";
            String value = memory ? String.format("0x%08X", source.word((ref[s] >> 9) & 1, ref[s] & 511))
                                  : Integer.toString(source.wire(cellWire[s]));
            return describe(s) + "   /   " + value + "   /   chip clock " + source.clocks();
        }
        return null;
    }

    /** Restores damaged slots whose position is air or another Proteus block. Returns {restored, blocked}. */
    int[] repair() {
        int restored = 0;
        int blocked = 0;
        for (int s = damaged.nextSetBit(0); s >= 0; s = damaged.nextSetBit(s + 1)) {
            BlockPos p = BlockPos.of(pos[s]);
            BlockState st = level.getBlockState(p);
            if (st.isAir() || st.getBlock() instanceof ProteusBlocks.Managed) {
                int v = Math.max(0, shown[s]);
                level.setBlock(p, state(s, v), FLAGS);
                shown[s] = v;
                damaged.clear(s);
                restored++;
            } else {
                blocked++;
            }
        }
        return new int[] {restored, blocked};
    }

    // ------------------------------------------------------------------ display

    /** What the displays should show, sampled from the simulation and the operator settings. */
    record View(Chip venue, Chip racer, int bus, boolean running, boolean cancelFirst, boolean replay, int offset, int tieRow) {}

    int desired(int s, View v) {
        int r = ref[s];
        switch (type[s]) {
            case T_LANE:
                return (v.bus >>> r) & 1;
            case T_LAMP:
                return (v.bus >>> (r == 0 ? 3 : r == 1 ? 4 : 2)) & 1;
            case T_PAD: {
                Chip c = (r >>> 8) == Layout.VENUE ? v.venue : v.racer;
                int bit = r & 15;
                int group = (r >>> 4) & 15;
                if (c == null) {
                    return 0;
                }
                return switch (group) {
                    case 0 -> (c.hostInput() >>> bit) & 1;
                    case 1 -> (c.hostStatus() >>> bit) & 1;
                    default -> (v.bus >>> bit) & 1;
                };
            }
            case T_CONTROL:
                return switch (r) {
                    case ProteusBlocks.ROLE_RUN -> v.running ? 1 : 0;
                    case ProteusBlocks.ROLE_POLICY -> v.cancelFirst ? 1 : 0;
                    case ProteusBlocks.ROLE_REPLAY -> v.replay ? 1 : 0;
                    default -> 0;
                };
            case T_DIAL:
                return v.offset + 16;
            case T_CELL: {
                Chip c = (r >>> 16) == Layout.VENUE ? v.venue : v.racer;
                return c == null ? 0 : c.wire(cellWire[s]);
            }
            default: {
                int chip = r >>> 12;
                Chip c = chip == Layout.VENUE ? v.venue : v.racer;
                if (c == null) {
                    return 0;
                }
                int row = r & 511;
                if (c.lastRow() == row) {
                    return 2;
                }
                if (c.word((r >>> 9) & 1, row) == 0) {
                    return 0;
                }
                return chip == Layout.VENUE && row == v.tieRow ? 3 : 1;
            }
        }
    }

    /**
     * Pushes at most {@code budget} changed block states: every fast slot first, then cells and
     * SRAM rows from a rotating cursor. A slot whose world block is no longer the expected managed
     * block is marked damaged and never overwritten here.
     */
    int sync(View v, int budget) {
        int changed = 0;
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (int s = 0; s < fastSlots; s++) {
            changed += push(s, v, m);
        }
        int span = slots - fastSlots;
        for (int k = 0; k < span && changed < budget; k++) {
            int s = fastSlots + syncCursor;
            syncCursor = (syncCursor + 1) % span;
            changed += push(s, v, m);
        }
        return changed;
    }

    private int push(int s, View v, BlockPos.MutableBlockPos m) {
        if (damaged.get(s)) {
            return 0;
        }
        int want = desired(s, v);
        if (want == shown[s]) {
            return 0;
        }
        m.set(pos[s]);
        if (!level.isLoaded(m)) {
            return 0;
        }
        BlockState st = level.getBlockState(m);
        if (!intact(s, st)) {
            damaged.set(s);
            return 0;
        }
        level.setBlock(m, state(s, want), FLAGS);
        shown[s] = want;
        return 1;
    }

    // ------------------------------------------------------------------ building

    /** Finds an existing installation by its marker. */
    static BlockPos find(ServerLevel level) {
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos(0, 0, Layout.MARKER_Z);
        for (int y = level.getMinY(); y < level.getMaxY(); y++) {
            m.setY(y);
            if (level.getBlockState(m).is(ProteusBlocks.MARKER)) {
                return new BlockPos(0, y - 1, 0);
            }
        }
        return null;
    }

    /** Origin for a first build: the first air layer above the ground at x=0, z=0. */
    static BlockPos freshOrigin(ServerLevel level) {
        level.getChunk(0, 0);
        return new BlockPos(0, level.getHeight(Heightmap.Types.WORLD_SURFACE, 0, 0), 0);
    }

    /** Null if a first build may start here, else the reason it may not. */
    static String checkFresh(ServerLevel level, BlockPos o) {
        if (!level.isFlat()) {
            return "this is not a superflat world. Create a fresh superflat world for the installation.";
        }
        // Level.getHeight returns the world's minimum height for an unloaded chunk.
        // On first login the player often has only a few chunks around spawn.
        for (int x = Layout.MIN_X >> 4; x <= Layout.MAX_X >> 4; x++) {
            for (int z = Layout.MIN_Z >> 4; z <= Layout.MAX_Z >> 4; z++) {
                level.getChunk(x, z);
            }
        }
        for (int x = Layout.MIN_X; x <= Layout.MAX_X; x++) {
            for (int z = Layout.MIN_Z; z <= Layout.MAX_Z; z++) {
                int h = level.getHeight(Heightmap.Types.WORLD_SURFACE, o.getX() + x, o.getZ() + z);
                if (h != o.getY()) {
                    return "the ground is not flat at " + (o.getX() + x) + " " + (o.getZ() + z) + " (height " + h + ", expected " + o.getY() + ").";
                }
            }
        }
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (int x = Layout.MIN_X; x <= Layout.MAX_X; x++) {
            for (int z = Layout.MIN_Z; z <= Layout.MAX_Z; z++) {
                for (int y = 0; y < Layout.HEIGHT; y++) {
                    m.set(o.getX() + x, o.getY() + y, o.getZ() + z);
                    BlockState st = level.getBlockState(m);
                    if (!st.isAir()) {
                        return "the site is not empty: " + BuiltInRegistries.BLOCK.getKey(st.getBlock()) + " at "
                                + m.getX() + " " + m.getY() + " " + m.getZ() + ". Nothing was changed.";
                    }
                }
            }
        }
        return null;
    }

    /** Ordered placements for the whole installation. */
    static final class Plan {
        final List<Long> at = new ArrayList<>();
        final List<BlockState> states = new ArrayList<>();
        final Set<Block> palette = new HashSet<>();
        final Set<Long> reserved = new HashSet<>();

        void put(BlockPos p, BlockState s) {
            if (!(s.getBlock() instanceof ProteusBlocks.Managed) && reserved.contains(p.asLong())) {
                return; // a managed slot goes here; place it once, later in the plan
            }
            at.add(p.asLong());
            states.add(s);
            palette.add(s.getBlock());
        }

        void put(BlockPos p, Block b) {
            put(p, b.defaultBlockState());
        }
    }

    Plan plan() {
        Plan plan = new Plan();
        for (int s = 0; s < slots; s++) {
            plan.reserved.add(pos[s]);
        }
        BlockState[] accent = {Blocks.CONCRETE.lightBlue().defaultBlockState(), Blocks.CONCRETE.orange().defaultBlockState()};
        BlockState[] glass = {Blocks.STAINED_GLASS.lightBlue().defaultBlockState(), Blocks.STAINED_GLASS.orange().defaultBlockState()};
        Block dark = Blocks.CONCRETE.black();
        // Dies: background, frame rings and the clock seam.
        for (int chip = 0; chip < 2; chip++) {
            for (int col = -2; col < Layout.DIE_W + 1; col++) {
                int x = Layout.dieX(chip, col);
                for (int z = Layout.DIE_Z0 - 2; z <= Layout.DIE_Z1 + 2; z++) {
                    boolean inside = col >= 0 && col < Layout.DIE_W && z >= Layout.DIE_Z0 && z <= Layout.DIE_Z1;
                    boolean ring1 = !inside && col >= -1 && col <= Layout.DIE_W && z >= Layout.DIE_Z0 - 1 && z <= Layout.DIE_Z1 + 1;
                    if (inside) {
                        plan.put(at(x, 0, z), z == Layout.SEAM_Z ? accent[chip] : dark.defaultBlockState());
                    } else if (ring1) {
                        plan.put(at(x, 0, z), accent[chip]);
                    } else if (col < Layout.DIE_W) {
                        plan.put(at(x, 0, z), Blocks.POLISHED_DEEPSLATE);
                    }
                }
            }
            // Glass rail on the outer edge, so the die reads as a chip from above.
            for (int z = Layout.DIE_Z0 - 2; z <= Layout.DIE_Z1 + 2; z += 2) {
                plan.put(at(Layout.dieX(chip, -2), 1, z), glass[chip]);
            }
            // SRAM walls with frames and the row-15 marker.
            for (int macro = 0; macro < 2; macro++) {
                int x0 = Layout.memoryX0(chip, macro);
                for (int x = x0 - 1; x <= x0 + Layout.MEM_COLS; x++) {
                    for (int y = 0; y <= Layout.MEM_LEVELS + 1; y++) {
                        boolean edge = x == x0 - 1 || x == x0 + Layout.MEM_COLS || y == 0 || y == Layout.MEM_LEVELS + 1;
                        if (edge) {
                            boolean tie = chip == Layout.VENUE && y == 0 && x == x0 + 15;
                            plan.put(at(x, y, Layout.MEM_Z), tie ? Blocks.GOLD_BLOCK.defaultBlockState()
                                    : (y == Layout.MEM_LEVELS + 1 ? accent[chip] : dark.defaultBlockState()));
                        }
                    }
                    plan.put(at(x, 0, Layout.MEM_Z + 1), Blocks.POLISHED_DEEPSLATE);
                    plan.put(at(x, 0, Layout.MEM_Z + 2), Blocks.POLISHED_DEEPSLATE);
                    plan.put(at(x, 0, Layout.MEM_Z - 1), Blocks.POLISHED_DEEPSLATE);
                }
            }
        }
        // Trading floor: dark tiles, white border, yellow hazard lines around the bus, lanterns.
        for (int x = -Layout.FLOOR; x <= Layout.FLOOR; x++) {
            for (int z = Layout.DIE_Z0 - 2; z <= Layout.DIE_Z1 + 2; z++) {
                boolean lane = z >= 0 && z <= 14 && (z & 1) == 0;
                if (lane) {
                    continue;
                }
                Block b;
                if (Math.abs(x) == Layout.FLOOR || z == Layout.DIE_Z0 - 2 || z == Layout.DIE_Z1 + 2) {
                    b = Blocks.CONCRETE.white();
                } else if (z == -2 || z == 16) {
                    b = ((x & 1) == 0) ? Blocks.CONCRETE.yellow() : dark;
                } else if (z >= 0 && z <= 14) {
                    b = dark;
                } else if (x % 6 == 0 && z % 6 == 3 && !(Math.abs(x) <= Layout.DECK_X && z >= Layout.DECK_Z0 && z <= Layout.DECK_Z1)) {
                    b = Blocks.SEA_LANTERN;
                } else {
                    b = ((x + z) & 1) == 0 ? Blocks.POLISHED_DEEPSLATE : Blocks.DEEPSLATE_TILES;
                }
                plan.put(at(x, 0, z), b);
            }
        }
        for (int bit = 0; bit < 8; bit++) {
            for (int x = -Layout.FLOOR; x <= Layout.FLOOR; x++) {
                plan.put(at(x, 0, Layout.laneZ(bit)), state(laneSlot(bit, x), 0));
            }
        }
        // Pads.
        for (int s = 0; s < fastSlots; s++) {
            if (type[s] == T_PAD || type[s] == T_LAMP) {
                plan.put(BlockPos.of(pos[s]), state(s, 0));
            }
        }
        // Board: black wall with sea-lantern trim and glass wings.
        for (int x = -20; x <= 20; x++) {
            for (int y = 0; y <= 16; y++) {
                boolean trim = y == 16 || Math.abs(x) == 20;
                plan.put(at(x, y, Layout.BOARD_Z), trim ? Blocks.SEA_LANTERN.defaultBlockState() : dark.defaultBlockState());
            }
        }
        for (int z = Layout.BOARD_Z + 1; z <= Layout.BOARD_Z + 3; z++) {
            for (int y = 1; y <= 10; y++) {
                plan.put(at(-20, y, z), Blocks.GLASS);
                plan.put(at(20, y, z), Blocks.GLASS);
            }
        }
        // Operator deck: glass floor over lanterns, glass parapet, desk with controls.
        for (int x = -Layout.DECK_X; x <= Layout.DECK_X; x++) {
            for (int z = Layout.DECK_Z0; z <= Layout.DECK_Z1; z++) {
                plan.put(at(x, 0, z), ((x + z) & 1) == 0 ? Blocks.SEA_LANTERN : Blocks.POLISHED_DEEPSLATE);
                plan.put(at(x, 1, z), Blocks.GLASS);
                boolean edge = Math.abs(x) == Layout.DECK_X || z == Layout.DECK_Z0;
                if (edge) {
                    plan.put(at(x, 2, z), Blocks.STAINED_GLASS.lightBlue());
                }
            }
        }
        for (int x = -7; x <= 5; x++) {
            plan.put(at(x, 2, Layout.DESK_Z), Blocks.POLISHED_BLACKSTONE);
        }
        for (int s = 0; s < fastSlots; s++) {
            if (type[s] == T_CONTROL || type[s] == T_DIAL) {
                plan.put(BlockPos.of(pos[s]), state(s, type[s] == T_DIAL ? 16 : 0));
            }
        }
        plan.put(at(0, 1, Layout.MARKER_Z), ProteusBlocks.MARKER);
        Marquee.place(this, plan);
        // Cells and SRAM rows last, so the dies light up as the build completes.
        for (int s = fastSlots; s < slots; s++) {
            plan.put(BlockPos.of(pos[s]), state(s, 0));
        }
        return plan;
    }

    private int laneSlot(int bit, int x) {
        return bit * 43 + (x + Layout.FLOOR);
    }

    /** Null if a rebuild may overwrite every planned position, else the first conflict. */
    String checkRebuild(Plan plan) {
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (int i = 0; i < plan.at.size(); i++) {
            m.set(plan.at.get(i));
            BlockState st = level.getBlockState(m);
            if (!st.isAir() && !plan.palette.contains(st.getBlock()) && !(st.getBlock() instanceof ProteusBlocks.Managed)) {
                return BuiltInRegistries.BLOCK.getKey(st.getBlock()) + " at " + m.getX() + " " + m.getY() + " " + m.getZ()
                        + " is not part of the installation. Nothing was changed.";
            }
        }
        return null;
    }

    /** After a build: every slot shows its initial value and nothing is damaged. */
    void markBuilt() {
        damaged.clear();
        for (int s = 0; s < slots; s++) {
            shown[s] = type[s] == T_DIAL ? 16 : 0;
        }
    }

    /** Settings stored in the desk controls: {policy lit, replay lit, dial value} or null. */
    int[] readSettings() {
        int[] out = new int[3];
        for (int s = 0; s < fastSlots; s++) {
            if (type[s] == T_CONTROL && (ref[s] == ProteusBlocks.ROLE_POLICY || ref[s] == ProteusBlocks.ROLE_REPLAY)) {
                BlockState st = level.getBlockState(BlockPos.of(pos[s]));
                if (!intact(s, st)) {
                    return null;
                }
                out[ref[s] == ProteusBlocks.ROLE_POLICY ? 0 : 1] = valueOf(st);
            } else if (type[s] == T_DIAL) {
                BlockState st = level.getBlockState(BlockPos.of(pos[s]));
                if (!intact(s, st)) {
                    return null;
                }
                out[2] = valueOf(st);
            }
        }
        return out;
    }
}
