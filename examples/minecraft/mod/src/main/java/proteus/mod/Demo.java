package proteus.mod;

import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.zip.CRC32;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerBossEvent;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.BossEvent;
import net.minecraft.world.entity.Display;
import net.minecraft.world.level.block.state.BlockState;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import proteus.Chip;
import proteus.Ledger;
import proteus.Netlist;
import proteus.Observer;
import proteus.Programs;
import proteus.Race;
import proteus.Session;

/**
 * The operator: settings, the build job, the paced run and everything shown about it. The run is
 * the same {@link Session} that {@link Race#run} completes in one call; here it advances a bounded
 * number of clocks per server tick and every display is derived from the chips' actual state.
 */
public final class Demo {
    private static final Logger LOG = LoggerFactory.getLogger("proteus");
    private static final Demo INSTANCE = new Demo();
    private static final int BUILD_PER_TICK = 6000;
    private static final int SYNC_PER_TICK = 1500;
    private static final int SWEEP_PER_TICK = 2000;
    private static final long LOAD_NANOS = 20_000_000L;

    public static Demo get() {
        return INSTANCE;
    }

    private MinecraftServer server;
    private Installation inst;
    private Displays displays;
    private boolean settingsLoaded;

    private boolean cancelFirst;
    private int offset;
    private boolean replay;

    private Installation.Plan buildPlan;
    private int buildIndex;
    private Installation building;

    private Race racePolicyFill;
    private Race racePolicyCancel;
    private Session session;
    private Observer observer;
    private Chip shownVenue;
    private Chip shownRacer;
    private int shownBus;
    private int runs;
    private boolean lastRunCancelFirst;
    private int lastRunOffset;
    private boolean lastRunReplay;
    private String resultLine;
    private int tieRow = -1;
    private int idleTicks;
    private int ticks;
    private ServerBossEvent bar;

    // ------------------------------------------------------------------ lifecycle

    void start(MinecraftServer server) {
        this.server = server;
        ticks = idleTicks = runs = 0;
        cancelFirst = replay = false;
        offset = shownBus = 0;
        resultLine = null;
        shownVenue = shownRacer = null;
        building = null;
        inst = null;
        displays = null;
        session = null;
        observer = null;
        buildPlan = null;
        settingsLoaded = false;
        bar = new ServerBossEvent(UUID.randomUUID(), Component.literal("Proteus"), BossEvent.BossBarColor.BLUE,
                BossEvent.BossBarOverlay.PROGRESS);
        bar.setVisible(false);
    }

    void stop(MinecraftServer server) {
        if (bar != null) {
            bar.removeAllPlayers();
        }
        this.server = null;
        inst = null;
        displays = null;
        session = null;
        buildPlan = null;
    }

    private Race race(boolean cancel) {
        if (racePolicyFill == null) {
            racePolicyFill = new Race(false);
            racePolicyCancel = new Race(true);
            tieRow = Programs.changedRows(Programs.venue(false), Programs.venue(true)).get(0);
        }
        return cancel ? racePolicyCancel : racePolicyFill;
    }

    /** Attaches to an existing installation in the overworld, if any. */
    private Installation attach() {
        if (inst != null || server == null || buildPlan != null || !server.overworld().isFlat()) {
            return inst;
        }
        ServerLevel level = server.overworld();
        BlockPos o = Installation.find(level);
        if (o == null) {
            return null;
        }
        use(new Installation(level, o, Netlist.builtin()));
        inst.checkAll();
        return inst;
    }

    private void use(Installation i) {
        inst = i;
        race(false);
        displays = new Displays(i.level);
        definePanels();
        if (!settingsLoaded) {
            int[] s = i.readSettings();
            if (s != null) {
                cancelFirst = s[0] != 0;
                replay = s[1] != 0;
                offset = s[2] - 16;
            }
            settingsLoaded = true;
        }
    }

    // ------------------------------------------------------------------ commands

    int build(ServerLevel level, Feedback out) {
        if (buildPlan != null) {
            out.fail("A build is already in progress (" + (100 * buildIndex / buildPlan.at.size()) + "%).");
            return 0;
        }
        if (session != null) {
            out.fail("Wait for the current run to finish.");
            return 0;
        }
        if (level != server.overworld()) {
            out.fail("Build the installation in the overworld of a fresh superflat world.");
            return 0;
        }
        BlockPos existing = Installation.find(level);
        Installation next;
        Installation.Plan plan;
        if (existing != null) {
            next = new Installation(level, existing, Netlist.builtin());
            plan = next.plan();
            String why = next.checkRebuild(plan);
            if (why != null) {
                out.fail("Refusing to rebuild: " + why);
                return 0;
            }
            out.ok("Rebuilding the existing installation in place (" + plan.at.size() + " blocks).");
        } else {
            BlockPos o = Installation.freshOrigin(level);
            String why = Installation.checkFresh(level, o);
            if (why != null) {
                out.fail("Refusing to build: " + why);
                return 0;
            }
            next = new Installation(level, o, Netlist.builtin());
            plan = next.plan();
            out.ok("Building two Proteus chips on a fresh site at y=" + o.getY() + " (" + plan.at.size()
                    + " blocks, about " + (plan.at.size() / BUILD_PER_TICK + 1) + " ticks).");
        }
        if (displays != null) {
            displays.clear(Installation.region(next.origin));
        } else {
            new Displays(level).clear(Installation.region(next.origin));
        }
        inst = null;
        displays = null;
        building = next;
        buildPlan = plan;
        buildIndex = 0;
        LOG.info("[proteus] build started at {} with {} placements", next.origin, plan.at.size());
        return 1;
    }

    int run(Feedback out) {
        Installation i = attach();
        if (i == null) {
            out.fail(buildPlan != null ? "The installation is still being built." : "No installation. Run /proteus build in a fresh superflat world first.");
            return 0;
        }
        int damaged = i.checkAll();
        if (damaged > 0) {
            refuseDamaged(out, damaged);
            return 0;
        }
        boolean restarted = session != null;
        Race race = race(cancelFirst);
        session = race.session(offset, replay);
        observer = new Observer();
        shownVenue = session.venue;
        shownRacer = session.racer;
        runs++;
        lastRunCancelFirst = cancelFirst;
        lastRunOffset = offset;
        lastRunReplay = replay;
        resultLine = null;
        idleTicks = 0;
        String msg = (restarted ? "Restarted: run #" : "Run #") + runs + " is programming both chips through their nibble ports. "
                + "Arrival gap " + signed(offset) + " clocks, replay " + (replay ? "on" : "off") + ".";
        out.ok(msg);
        LOG.info("[proteus] run {} start policy={} offset={} replay={}", runs, cancelFirst ? "cancel" : "fill", offset, replay);
        return 1;
    }

    private void refuseDamaged(Feedback out, int damaged) {
        out.fail("Refusing to run: " + damaged + " simulation block" + (damaged == 1 ? " is" : "s are")
                + " missing or changed. Every gate, register, SRAM row, pad and bus lane must be in place.");
        for (String d : inst.describeDamage(4)) {
            out.fail("  " + d);
        }
        out.fail("Use /proteus repair to restore them.");
        LOG.info("[proteus] run refused: {} damaged blocks", damaged);
    }

    int repair(Feedback out) {
        Installation i = attach();
        if (i == null) {
            out.fail("No installation to repair.");
            return 0;
        }
        i.checkAll();
        int[] r = i.repair();
        if (r[1] > 0) {
            out.fail("Restored " + r[0] + " blocks; " + r[1] + " positions are occupied by other blocks. Remove them and repair again.");
            return r[0] > 0 ? 1 : 0;
        }
        out.ok("Restored " + r[0] + " simulation blocks. The installation is intact.");
        LOG.info("[proteus] repaired {} blocks", r[0]);
        return 1;
    }

    int policy(boolean cancel, Feedback out) {
        cancelFirst = cancel;
        out.ok("Tie policy: " + policyName(cancel) + ". The two venue images differ only in table row "
                + tieRowText() + "; the next run reloads the venue." + (session != null ? " (Current run unchanged.)" : ""));
        return 1;
    }

    int offset(int value, Feedback out) {
        offset = Math.max(-16, Math.min(16, value));
        out.ok("Arrival gap " + signed(offset) + " clocks: " + gapText(offset) + ".");
        return 1;
    }

    int replay(boolean on, Feedback out) {
        replay = on;
        out.ok("Replay " + (on ? "on: the venue repeats event 4 at the end of the session." : "off."));
        return 1;
    }

    int status(Feedback out) {
        Installation i = attach();
        out.ok("Settings: tie " + policyName(cancelFirst) + ", gap " + signed(offset) + ", replay " + (replay ? "on" : "off") + ".");
        if (i == null) {
            out.ok(buildPlan != null ? "Installation: building." : "Installation: none. /proteus build in a fresh superflat world.");
            return 1;
        }
        int d = i.checkAll();
        out.ok("Installation at " + i.origin.getX() + " " + i.origin.getY() + " " + i.origin.getZ() + ": " + i.slotCount()
                + " simulation blocks, " + (d == 0 ? "intact." : d + " damaged."));
        if (session != null) {
            out.ok("Run #" + runs + ": " + session.phase().label + ".");
        } else if (resultLine != null) {
            out.ok("Last result: " + resultLine);
        }
        return 1;
    }

    int view(ServerPlayer p, Feedback out) {
        if (!p.getAbilities().mayfly) {
            out.fail("The overhead view requires flight. Use Creative mode or visit /proteus desk.");
            return 0;
        }
        BlockPos o = destination(p, out);
        if (o == null) return 0;
        teleport(p, o.getX() + 0.5, o.getY() + 118, o.getZ() + 77.5, 180f, 54f, true);
        out.ok("Overview: the race generator is on the left, the venue on the right, the trading floor between them.");
        return 1;
    }

    int desk(ServerPlayer p, Feedback out) {
        BlockPos o = destination(p, out);
        if (o == null) return 0;
        teleport(p, o.getX() - 0.35, o.getY() + 2, o.getZ() + Layout.DESK_Z + 4.15, 180f, -5f, false);
        out.ok("Operator desk. Right-click: TIE policy, -1 / +1 arrival gap, RUN, RPL replay, SKY overview.");
        return 1;
    }

    int board(ServerPlayer p, Feedback out) {
        BlockPos o = destination(p, out);
        if (o == null) return 0;
        boolean fly = p.getAbilities().mayfly;
        teleport(p, o.getX() + 0.5, o.getY() + (fly ? 8 : 1), o.getZ() - 15.5, 180f, fly ? -9f : -19f, fly);
        out.ok("Event board. Read the execution type and compare the three positions. /proteus desk to return.");
        return 1;
    }

    int row(ServerPlayer p, Feedback out) {
        BlockPos o = destination(p, out);
        if (o == null) return 0;
        int[] at = Layout.memory(Layout.VENUE, 0, tieRow);
        teleport(p, o.getX() + at[0] + 0.5, o.getY() + 1, o.getZ() + at[2] + 4.5, 180f, 12f, false);
        out.ok("Right-click the highlighted SRAM word to switch the next run. /proteus desk to return.");
        return 1;
    }

    private BlockPos destination(ServerPlayer player, Feedback out) {
        Installation i = attach();
        if (i == null || player.level() != i.level) {
            out.fail("The trading floor must be built in this world first.");
            return null;
        }
        return i.origin;
    }

    private static void teleport(ServerPlayer p, double x, double y, double z, float yaw, float pitch, boolean fly) {
        ServerLevel level = (ServerLevel) p.level();
        if (fly && p.getAbilities().mayfly) {
            p.getAbilities().flying = true;
            p.onUpdateAbilities();
        }
        p.teleportTo(level, x, y, z, Set.of(), yaw, pitch, false);
    }

    /** Right-click on a desk control. */
    void onUse(ServerLevel level, BlockPos pos, BlockState state, ServerPlayer player) {
        Feedback out = Feedback.player(player);
        if (inst == null || inst.level != level) return;
        if (state.is(ProteusBlocks.CELL) || state.is(ProteusBlocks.MEMORY)) {
            String info = inst.inspect(pos, state, view());
            if (info == null) return;
            out.ok(info);
            int[] row = Layout.memory(Layout.VENUE, 0, tieRow);
            if (inst.at(row[0], row[1], row[2]).equals(pos)) policy(!cancelFirst, out);
            return;
        }
        if (state.is(ProteusBlocks.DIAL)) {
            out.ok("Arrival gap " + signed(offset) + " clocks: " + gapText(offset) + ". Use -1 and +1.");
            return;
        }
        if (state.is(ProteusBlocks.MARKER)) {
            status(out);
            return;
        }
        int role = state.getValue(ProteusBlocks.ROLE);
        level.playSound(null, pos, SoundEvents.STONE_BUTTON_CLICK_ON, SoundSource.BLOCKS, 0.6f, 1.2f);
        switch (role) {
            case ProteusBlocks.ROLE_RUN -> run(out);
            case ProteusBlocks.ROLE_POLICY -> policy(!cancelFirst, out);
            case ProteusBlocks.ROLE_REPLAY -> replay(!replay, out);
            case ProteusBlocks.ROLE_MINUS -> offset(offset - 1, out);
            case ProteusBlocks.ROLE_PLUS -> offset(offset + 1, out);
            default -> view(player, out);
        }
    }

    // ------------------------------------------------------------------ tick

    void tick(MinecraftServer s) {
        if (server == null) {
            return;
        }
        ticks++;
        if (buildPlan != null) {
            buildStep();
            return;
        }
        Installation i = inst;
        if (i == null) {
            // Look for an installation once, and only in superflat worlds.
            if (ticks == 1 && server.overworld().isFlat()) {
                attach();
            }
            return;
        }
        i.sweep(SWEEP_PER_TICK);
        if (session != null && i.damagedCount() > 0) {
            onDamage();
        }
        if (session != null) {
            advanceRun();
        } else {
            idleTicks++;
        }
        i.sync(view(), SYNC_PER_TICK);
        if ((ticks & 1) == 0) {
            updatePanels();
            displays.update();
        }
        updateBar(i);
    }

    private void buildStep() {
        Installation b = building;
        int end = Math.min(buildPlan.at.size(), buildIndex + BUILD_PER_TICK);
        BlockPos.MutableBlockPos m = new BlockPos.MutableBlockPos();
        for (; buildIndex < end; buildIndex++) {
            m.set(buildPlan.at.get(buildIndex));
            b.level.setBlock(m, buildPlan.states.get(buildIndex), Installation.FLAGS);
        }
        float progress = buildIndex / (float) buildPlan.at.size();
        bar.setName(Component.literal("Building the Proteus installation"));
        bar.setColor(BossEvent.BossBarColor.YELLOW);
        bar.setProgress(progress);
        showBar(b.level);
        if (buildIndex >= buildPlan.at.size()) {
            buildPlan = null;
            building = null;
            b.markBuilt();
            settingsLoaded = true;
            use(b);
            broadcast(Component.literal("Proteus installation ready: " + b.slotCount()
                    + " simulation blocks. /proteus desk for the controls, /proteus view for the overview.").withStyle(ChatFormatting.GREEN));
            broadcast(ProteusCommands.navigation());
            LOG.info("[proteus] build complete at {}: {} simulation blocks", b.origin, b.slotCount());
        }
    }

    private int clockCap() {
        return switch (session.phase()) {
            case LOAD_VENUE, LOAD_RACER -> 2400;
            case SCHEDULE, ORDER -> 8;
            case ARMING -> 40;
            case RACE -> {
                int t = session.time();
                yield t < 26 ? 3 : t < 40 ? 1 : t < 56 ? 3 : 160;
            }
            default -> 0;
        };
    }

    private void advanceRun() {
        long deadline = System.nanoTime() + LOAD_NANOS;
        int ran = 0;
        while (!session.finished()) {
            if (ran >= clockCap()) {
                break;
            }
            session.step();
            ran++;
            if ((ran & 63) == 0 && System.nanoTime() > deadline) {
                break;
            }
        }
        shownBus = session.lastLevels();
        observer.feed(session);
        if (session.phase() == Session.Phase.FAILED) {
            broadcast(Component.literal("Run #" + runs + " stopped: " + session.error()).withStyle(ChatFormatting.RED));
            LOG.warn("[proteus] run {} failed: {}", runs, session.error());
            resultLine = "driver error: " + session.error();
            session = null;
        } else if (session.phase() == Session.Phase.DONE) {
            if (inst.checkAll() > 0) onDamage();
            else finishRun();
        }
    }

    private void onDamage() {
        if (session != null) {
            broadcast(Component.literal("Run #" + runs + " aborted: " + inst.damagedCount()
                    + " simulation block(s) were removed or changed during the run. Use /proteus repair.").withStyle(ChatFormatting.RED));
            for (String d : inst.describeDamage(3)) {
                broadcast(Component.literal("  " + d).withStyle(ChatFormatting.RED));
            }
            LOG.info("[proteus] run {} aborted by damage", runs);
            resultLine = "aborted: installation damaged";
            session = null;
        }
    }

    private void finishRun() {
        Session s = session;
        session = null;
        List<int[]> events = observer.events();
        String verdict = observer.verdict();
        String invalid = Ledger.check(events);
        int truth = verdict.equals("FILL") ? Session.QUANTITY : 0;
        int[] window = s.window();
        CRC32 crc = new CRC32();
        for (int v : window) {
            crc.update(v);
        }
        StringBuilder wire = new StringBuilder();
        for (int[] e : events) {
            if (wire.length() > 0) {
                wire.append(',');
            }
            wire.append(String.format("%02x%02x%02x%02x", e[0], e[1], e[2], e[3]));
        }
        int[] pos = new int[3];
        for (Ledger.Gateway g : Ledger.Gateway.values()) {
            pos[g.ordinal()] = invalid == null ? Ledger.position(events, g) : -1;
        }
        resultLine = verdict + " (gap " + signed(s.offset) + ", " + policyName(lastRunCancelFirst) + ", replay " + (s.replay ? "on" : "off") + ")";
        LOG.info("[proteus] run {} result policy={} offset={} replay={} verdict={} match={} cancel={} filled={} canceled={} events={} "
                        + "reference={} sequence_only={} no_dedup={} truth={} invalid={} window_crc32={}",
                runs, lastRunCancelFirst ? "cancel" : "fill", s.offset, s.replay, verdict, observer.matchAt, observer.cancelAt,
                observer.filledAt, observer.canceledAt, wire, pos[0], pos[1], pos[2], truth, invalid,
                String.format("%08x", crc.getValue()));

        boolean filled = verdict.equals("FILL");
        int at = filled ? observer.filledAt : observer.canceledAt;
        MutableComponent head = Component.literal("Run #" + runs + " result: ").withStyle(ChatFormatting.WHITE)
                .append(Component.literal(verdict).withStyle(filled ? ChatFormatting.GREEN : ChatFormatting.RED, ChatFormatting.BOLD))
                .append(Component.literal(filled ? " - the venue executed all 100 shares" : " - the venue canceled the order")
                        .withStyle(ChatFormatting.WHITE))
                .append(Component.literal(" at clock " + signed(at) + ". MATCH rose at " + signed(observer.matchAt)
                        + ", CANCEL at " + signed(observer.cancelAt) + tieNote()).withStyle(ChatFormatting.GRAY));
        broadcast(head);
        MutableComponent ev = Component.literal("P7 events: ").withStyle(ChatFormatting.AQUA);
        for (int[] e : events) {
            ev.append(Component.literal(eventShort(e) + "  ").withStyle(eventColor(e)));
        }
        broadcast(ev);
        if (invalid != null) {
            broadcast(Component.literal("The event stream is not a valid session: " + invalid).withStyle(ChatFormatting.RED));
        } else {
            MutableComponent led = Component.literal("Shares owned (truth from pins P3/P4: " + truth + "): ").withStyle(ChatFormatting.WHITE);
            for (Ledger.Gateway g : Ledger.Gateway.values()) {
                int p = pos[g.ordinal()];
                boolean ok = p == truth;
                led.append(Component.literal(g.label + " " + p + (ok ? " OK" : " WRONG") + "   ")
                        .withStyle(ok ? ChatFormatting.GREEN : ChatFormatting.RED));
            }
            broadcast(led);
        }
        broadcast(ProteusCommands.navigation());
        playSound(filled);
    }

    private String tieNote() {
        if (observer.matchAt == observer.cancelAt) {
            return ": a tie, so row " + tieRowText() + " decided (" + policyName(lastRunCancelFirst) + ").";
        }
        return observer.matchAt < observer.cancelAt ? ": MATCH arrived first." : ": CANCEL arrived first.";
    }

    private void playSound(boolean filled) {
        ServerLevel level = inst.level;
        BlockPos p = inst.at(0, 3, Layout.LAMP_Z);
        level.playSound(null, p, filled ? SoundEvents.NOTE_BLOCK_BELL.value() : SoundEvents.NOTE_BLOCK_PLING.value(),
                SoundSource.BLOCKS, 2f, filled ? 1.2f : 0.7f);
    }

    private Installation.View view() {
        return new Installation.View(shownVenue, shownRacer, shownBus, session != null, cancelFirst, replay, offset, tieRow);
    }

    // ------------------------------------------------------------------ boss bar and panels

    private void updateBar(Installation i) {
        if (session != null) {
            Session.Phase ph = session.phase();
            String extra = session.time() == Integer.MIN_VALUE ? "" : "   clock " + signed(session.time());
            bar.setName(Component.literal("Run #" + runs + ": " + ph.label + extra));
            bar.setColor(ph == Session.Phase.RACE ? BossEvent.BossBarColor.GREEN : BossEvent.BossBarColor.BLUE);
            bar.setProgress(Math.max(0f, Math.min(1f, session.phaseProgress())));
            showBar(i.level);
        } else if (idleTicks > 100 || resultLine == null) {
            bar.setVisible(false);
        } else {
            bar.setName(Component.literal("Run #" + runs + ": " + resultLine));
            bar.setColor(resultLine.startsWith("FILL") ? BossEvent.BossBarColor.GREEN : BossEvent.BossBarColor.RED);
            bar.setProgress(1f);
        }
    }

    private void showBar(ServerLevel level) {
        bar.setVisible(true);
        for (ServerPlayer p : level.players()) {
            if (!bar.getPlayers().contains(p)) {
                bar.addPlayer(p);
            }
        }
    }

    private void definePanels() {
        BlockPos o = inst.origin;
        double x = o.getX();
        double y = o.getY();
        double z = o.getZ();
        Display.BillboardConstraints v = Display.BillboardConstraints.VERTICAL;
        Display.BillboardConstraints c = Display.BillboardConstraints.CENTER;
        double board = z + Layout.BOARD_Z + 1.25;
        displays.define("title", x + 0.5, y + 13.5, board, 3.4f, Display.BillboardConstraints.FIXED, 400);
        displays.define("events", x - 9.5, y + 3.3, board, 2.55f, Display.BillboardConstraints.FIXED, 260);
        displays.define("ledgers", x + 10.5, y + 3.3, board, 2.55f, Display.BillboardConstraints.FIXED, 260);
        displays.define("status", x + 0.5, y + 11.1, board, 2.4f, Display.BillboardConstraints.FIXED, 560);
        displays.define("desk", x - 0.5, y + 5.31, z + Layout.DESK_Z + 0.45, 0.88f, Display.BillboardConstraints.FIXED, 320);
        displays.define("legend", x - 15.5, y + 2.0, z + 31.5, 0.8f, v, 200);
        displays.define("how", x + 15.5, y + 2.0, z + 31.5, 0.8f, v, 220);
        for (int color = 0; color < 3; color++) {
            displays.define("lamp" + color, x + Layout.lampCenterX(color) + 0.5, y + Layout.LAMP_HEIGHT + 1.3, z + Layout.LAMP_Z + 0.5, 1.2f, v, 120);
        }
        for (int bit : new int[] {0, 1, 2, 3, 4, 7}) {
            displays.define("lane" + bit, x + 0.5, y + 1.05, z + Layout.laneZ(bit) + 0.5, 0.55f, c, 300);
        }
        for (int chip = 0; chip < 2; chip++) {
            double cx = x + (chip == Layout.VENUE ? 68.5 : -67.5);
            displays.define("mem" + chip, cx, y + 15.5, z + Layout.MEM_Z + 1.5, 1.45f, v, 430);
            displays.define("regs" + chip, cx, y + 1.5, z + Layout.DIE_Z1 + 3.5, 1.6f, v, 400);
        }
        double tie = x + Layout.memoryX0(Layout.VENUE, 0) + 15.5;
        displays.define("tie", tie, y + 2.25, z + Layout.MEM_Z + 1.1, 0.75f, Display.BillboardConstraints.FIXED, 250);
    }

    private void updatePanels() {
        displays.set("title", Component.literal("WHO BOUGHT THE 100 SHARES?").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD));
        displays.set("status", statusPanel());
        displays.set("events", eventsPanel());
        displays.set("ledgers", ledgerPanel());
        displays.set("desk", deskPanel());
        displays.set("legend", legendPanel());
        displays.set("how", howPanel());
        displays.set("lamp0", lampLabel("FILLED", "P3", ChatFormatting.GREEN, (shownBus & 8) != 0));
        displays.set("lamp1", lampLabel("CANCELED", "P4", ChatFormatting.RED, (shownBus & 16) != 0));
        displays.set("lamp2", lampLabel("ARMED", "P2", ChatFormatting.YELLOW, (shownBus & 4) != 0));
        String[] lanes = {"P0 MATCH  race generator -> venue", "P1 CANCEL  race generator -> venue", "P2 ARMED  venue -> race generator",
            "", "", "", "", ""};
        lanes[3] = "P3 FILLED  venue verdict";
        lanes[4] = "P4 CANCELED  venue verdict";
        lanes[7] = "P7 EVENTS  venue UART, 20 clocks per bit";
        int[] colors = {0x3CE060, 0xFF5050, 0xFFD23C, 0x9CFF5A, 0xFF5AC8, 0, 0, 0x46E6FF};
        for (int bit : new int[] {0, 1, 2, 3, 4, 7}) {
            boolean on = ((shownBus >>> bit) & 1) != 0;
            displays.set("lane" + bit, Component.literal(lanes[bit] + (on ? "  HIGH" : "")).withColor(on ? 0xFFFFFF : colors[bit]));
        }
        for (int chip = 0; chip < 2; chip++) {
            boolean venue = chip == Layout.VENUE;
            Chip ch = venue ? shownVenue : shownRacer;
            String program = venue ? "venue image, " + policyName(lastShownPolicy()) : "race generator image";
            int words = ch == null ? 0 : countRows(ch);
            displays.set("mem" + chip, Component.literal("SRAM: 2 macros x 512 rows x 32 bits = 64-bit table entries\n")
                    .withStyle(ChatFormatting.WHITE)
                    .append(Component.literal(ch == null ? "empty until the first run programs it" : words + " rows hold the " + program
                            + (ch.lastRow() >= 0 ? "   active row " + ch.lastRow() : "")).withStyle(ChatFormatting.GRAY)));
            displays.set("regs" + chip, Component.literal((venue ? "Venue" : "Race generator")
                    + ": " + inst.layout.gates + " gates (north, by logic depth toward the pads) and "
                    + inst.layout.flops + " registers (south of the seam). One block per cell, lit = output 1.")
                    .withStyle(ChatFormatting.GRAY));
        }
        String word = shownVenue == null ? "unloaded" : String.format("0x%08X", shownVenue.word(0, tieRow));
        displays.set("tie", Component.literal("VENUE   /   SRAM ROW " + tieRowText() + "   /   " + word)
                .withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
                .append(Component.literal("\nNext run    " + policyName(cancelFirst)).withStyle(ChatFormatting.WHITE))
                .append(Component.literal("\nRight-click to change five bits\n▼").withStyle(ChatFormatting.YELLOW)));
    }

    private boolean lastShownPolicy() {
        return runs == 0 ? cancelFirst : lastRunCancelFirst;
    }

    private static int countRows(Chip c) {
        int n = 0;
        for (int r = 0; r < 512; r++) {
            if (c.word(0, r) != 0 || c.word(1, r) != 0) {
                n++;
            }
        }
        return n;
    }

    private Component lampLabel(String name, String pin, ChatFormatting color, boolean on) {
        return Component.literal(name).withStyle(on ? new ChatFormatting[] {color, ChatFormatting.BOLD} : new ChatFormatting[] {ChatFormatting.DARK_GRAY})
                .append(Component.literal("\n" + pin + (on ? " high" : " low")).withStyle(ChatFormatting.GRAY));
    }

    private Component statusPanel() {
        if (buildPlan != null) {
            return Component.literal("Building...").withStyle(ChatFormatting.YELLOW);
        }
        if (inst.damagedCount() > 0) {
            return Component.literal("DAMAGED: " + inst.damagedCount() + " simulation blocks missing. Runs are refused. /proteus repair")
                    .withStyle(ChatFormatting.RED, ChatFormatting.BOLD);
        }
        if (session != null) {
            int t = session.time();
            MutableComponent c = Component.literal("Run #" + runs + "  " + session.phase().label).withStyle(ChatFormatting.AQUA);
            if (t != Integer.MIN_VALUE) {
                c.append(Component.literal("   clock " + signed(t)).withStyle(ChatFormatting.WHITE, ChatFormatting.BOLD));
            } else {
                c.append(Component.literal(String.format("   %d%%", (int) (100 * session.phaseProgress()))).withStyle(ChatFormatting.WHITE));
            }
            c.append(Component.literal("\n" + pinsLine()).withStyle(ChatFormatting.GRAY));
            return c;
        }
        if (resultLine == null) {
            return Component.literal("Ready. Press RUN at the operator desk or type /proteus run.").withStyle(ChatFormatting.GREEN);
        }
        boolean filled = resultLine.startsWith("FILL");
        return Component.literal("Run #" + runs + " result: ").withStyle(ChatFormatting.WHITE)
                .append(Component.literal(resultLine).withStyle(filled ? ChatFormatting.GREEN : ChatFormatting.RED, ChatFormatting.BOLD))
                .append(Component.literal("\n" + pinsLine()).withStyle(ChatFormatting.GRAY));
    }

    private String pinsLine() {
        if (observer == null) {
            return "";
        }
        return "MATCH " + when(observer.matchAt) + "   CANCEL " + when(observer.cancelAt) + "   FILLED " + when(observer.filledAt)
                + "   CANCELED " + when(observer.canceledAt);
    }

    private static String when(int t) {
        return t == Integer.MIN_VALUE ? "-" : "@" + signed(t);
    }

    private Component eventsPanel() {
        MutableComponent c = Component.literal("P7    /    DECODED UART EVENTS\n\n").withStyle(ChatFormatting.AQUA, ChatFormatting.BOLD);
        c.append(Component.literal("Sequence   Type   Order   Quantity\n\n").withStyle(ChatFormatting.GRAY));
        if (observer == null) {
            return c.append(Component.literal("no run yet").withStyle(ChatFormatting.GRAY));
        }
        for (int[] e : observer.events()) {
            c.append(Component.literal(String.format("%02x %02x %02x %02x  ", e[0], e[1], e[2], e[3])).withStyle(ChatFormatting.GRAY))
                    .append(Component.literal(eventShort(e) + "\n").withStyle(eventColor(e)));
        }
        int pending = observer.pendingBytes();
        if (pending > 0 || observer.receiving()) {
            List<Integer> b = observer.bytes();
            StringBuilder sb = new StringBuilder();
            for (int k = b.size() - pending; k < b.size(); k++) {
                sb.append(String.format("%02x ", b.get(k)));
            }
            c.append(Component.literal(sb + (observer.receiving() ? "..." : "")).withStyle(ChatFormatting.WHITE));
        }
        return c;
    }

    private Component ledgerPanel() {
        MutableComponent c = Component.literal("CLIENT POSITIONS\n").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD);
        if (observer == null || session != null) {
            c.append(Component.literal("Three gateways read the same events.\nResults appear when the stream ends.\n\n")
                    .withStyle(ChatFormatting.GRAY));
            for (Ledger.Gateway g : Ledger.Gateway.values()) {
                c.append(Component.literal(g.label + ": " + g.rule + "\n").withStyle(ChatFormatting.DARK_GRAY));
            }
            return c;
        }
        List<int[]> events = observer.events();
        String invalid = Ledger.check(events);
        if (invalid != null) {
            return c.append(Component.literal("Invalid stream: " + invalid).withStyle(ChatFormatting.RED));
        }
        int truth = observer.verdict().equals("FILL") ? Session.QUANTITY : 0;
        c.append(Component.literal("Venue pins say: " + (truth > 0 ? "FILLED 100" : "CANCELED, 0 owned") + "\n\n")
                .withStyle(truth > 0 ? ChatFormatting.GREEN : ChatFormatting.RED));
        for (Ledger.Gateway g : Ledger.Gateway.values()) {
            int p = Ledger.position(events, g);
            boolean ok = p == truth;
            c.append(Component.literal(String.format("%-14s %3d  ", g.label, p)).withStyle(ChatFormatting.WHITE))
                    .append(Component.literal(ok ? "correct\n" : "WRONG\n").withStyle(ok ? ChatFormatting.GREEN : ChatFormatting.RED, ChatFormatting.BOLD))
                    .append(Component.literal("  " + g.rule + "\n").withStyle(ChatFormatting.GRAY));
        }
        return c;
    }

    private Component deskPanel() {
        MutableComponent panel = Component.literal("PROTEUS   /   ORDER 07   /   BUY 100").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD);
        panel.append(Component.literal("\nTie    " + (cancelFirst ? "CANCEL" : "FILL") + "     Gap    " + signed(offset)
                + "     Replay    " + (replay ? "ON" : "OFF")).withStyle(ChatFormatting.WHITE));
        if (session != null) {
            panel.append(Component.literal("\n" + session.phase().label).withStyle(ChatFormatting.AQUA));
        } else if (resultLine != null && observer != null && Ledger.check(observer.events()) == null) {
            boolean filled = observer.verdict().equals("FILL");
            var events = observer.events();
            panel.append(Component.literal("\n" + (filled ? "FILLED    100 SHARES" : "CANCELED    0 SHARES"))
                    .withStyle(filled ? ChatFormatting.GREEN : ChatFormatting.RED));
            panel.append(Component.literal("\nReference " + Ledger.position(events, Ledger.Gateway.REFERENCE)
                    + "    Seq only " + Ledger.position(events, Ledger.Gateway.SEQUENCE_ONLY)
                    + "    No dedup " + Ledger.position(events, Ledger.Gateway.NO_DEDUP)).withStyle(ChatFormatting.AQUA));
        } else {
            panel.append(Component.literal("\nRight-click RUN to race the cancel").withStyle(ChatFormatting.GREEN));
        }
        panel.append(Component.literal("\n/proteus board   •   /proteus view").withStyle(ChatFormatting.GRAY));
        return panel;
    }

    private Component legendPanel() {
        MutableComponent c = Component.literal("CELL COLOURS (lit = 1)\n").withStyle(ChatFormatting.WHITE, ChatFormatting.BOLD);
        String[] names = {"AN and", "NA nand", "AB and-not", "OR or", "NO nor", "OB or-not", "XO xor", "XN xnor", "NT not", "MX mux",
            "FF rising register", "FN falling register"};
        int[] colors = {0x2F6FD6, 0x4058C8, 0x38A0E0, 0x2FAE55, 0x1F8A48, 0x86C83A, 0xA050E0, 0x7A44C8, 0xB8BCC8, 0xE69A28, 0xE04040, 0xE0409C};
        for (int k = 0; k < names.length; k++) {
            c.append(Component.literal(names[k] + "\n").withColor(colors[k]));
        }
        return c.append(Component.literal("SRAM: cyan data, gold tie row, white active").withStyle(ChatFormatting.GRAY));
    }

    private Component howPanel() {
        return Component.literal("THE QUESTION\n").withStyle(ChatFormatting.GOLD, ChatFormatting.BOLD)
                .append(Component.literal("You rest a 100-share buy and send a cancel.\nThe venue answers with sequence 4.\nDid you buy?\n\n")
                        .withStyle(ChatFormatting.WHITE))
                .append(Component.literal("Sequence 4 is E (executed) or C (canceled).\nOnly the event type tells you. On a tie,\n"
                        + "one SRAM row picks the winner.").withStyle(ChatFormatting.GRAY));
    }

    // ------------------------------------------------------------------ text helpers

    private String tieRowText() {
        race(false);
        return Integer.toString(tieRow);
    }

    static String policyName(boolean cancel) {
        return cancel ? "cancel wins ties" : "fill wins ties";
    }

    static String signed(int v) {
        return v > 0 ? "+" + v : Integer.toString(v);
    }

    static String gapText(int off) {
        if (off == 0) {
            return "both requests reach the venue on the same clock (a tie)";
        }
        return off < 0 ? "the cancel arrives " + (-off) + " clock" + (off == -1 ? "" : "s") + " before the match"
                : "the match arrives " + off + " clock" + (off == 1 ? "" : "s") + " before the cancel";
    }

    static String eventShort(int[] e) {
        String what = switch (e[1]) {
            case Ledger.ACCEPT -> "ACCEPTED";
            case Ledger.FILL -> "EXECUTED " + e[3];
            case Ledger.CANCELED -> "CANCELED " + e[3];
            case Ledger.TOO_LATE -> "CANCEL TOO LATE";
            case Ledger.REJECT -> "REJECTED";
            default -> "?";
        };
        return "#" + e[0] + " " + (char) e[1] + " " + what;
    }

    static ChatFormatting eventColor(int[] e) {
        return switch (e[1]) {
            case Ledger.FILL -> ChatFormatting.GREEN;
            case Ledger.CANCELED -> ChatFormatting.RED;
            case Ledger.TOO_LATE -> ChatFormatting.LIGHT_PURPLE;
            case Ledger.REJECT -> ChatFormatting.DARK_RED;
            default -> ChatFormatting.YELLOW;
        };
    }

    private void broadcast(Component c) {
        if (server != null) {
            server.getPlayerList().broadcastSystemMessage(c, false);
        }
    }

    /** Command or player feedback. */
    interface Feedback {
        void ok(String s);

        void fail(String s);

        static Feedback player(ServerPlayer p) {
            return new Feedback() {
                @Override
                public void ok(String s) {
                    p.sendSystemMessage(Component.literal(s).withStyle(ChatFormatting.GRAY));
                }

                @Override
                public void fail(String s) {
                    p.sendSystemMessage(Component.literal(s).withStyle(ChatFormatting.RED));
                }
            };
        }
    }
}
