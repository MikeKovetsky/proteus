// SPDX-License-Identifier: Apache-2.0
package demo;

import com.mojang.blaze3d.platform.InputConstants;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.fabric.api.client.gametest.v1.FabricClientGameTest;
import net.fabricmc.fabric.api.client.gametest.v1.context.ClientGameTestContext;
import net.fabricmc.fabric.api.client.gametest.v1.context.TestServerContext;
import net.fabricmc.fabric.api.client.gametest.v1.screenshot.TestScreenshotOptions;
import net.fabricmc.fabric.api.client.message.v1.ClientReceiveMessageEvents;
import net.minecraft.client.CloudStatus;
import net.minecraft.client.gui.screens.worldselection.WorldCreationUiState;
import net.minecraft.commands.CommandSource;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.network.chat.Component;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.levelgen.presets.WorldPresets;

/** Run only in a fresh, isolated Fabric game test. Exercise the installed mod as a player. */
public final class PlayTest implements FabricClientGameTest {
    private final List<String> messages = new ArrayList<>();

    private static void command(TestServerContext server, String args) {
        dispatch(server, args, true);
    }

    private static void dispatch(TestServerContext server, String args, boolean shouldSucceed) {
        server.runOnServer(s -> {
            var player = s.getPlayerList().getPlayers().getFirst();
            int[] result = {-1};
            var source = player.createCommandSourceStack().withSource(new CommandSource() {
                public boolean acceptsSuccess() { return true; }
                public boolean acceptsFailure() { return true; }
                public boolean shouldInformAdmins() { return false; }
                public void sendSystemMessage(Component c) {
                    System.out.println("PROTEUS_COMMAND " + args + " " + c.getString());
                    player.sendSystemMessage(c);
                }
            }).withCallback((ok, n) -> result[0] = ok ? n : -1);
            s.getCommands().performPrefixedCommand(source, "proteus " + args);
            if ((result[0] > 0) != shouldSucceed) throw new AssertionError("Unexpected command result " + result[0] + " for /proteus " + args);
        });
    }

    private void click(ClientGameTestContext ctx, BlockPos pos, String feedback) {
        ctx.runOnClient(c -> messages.clear());
        ctx.getInput().lookAt(pos);
        ctx.waitTicks(5);
        ctx.runOnClient(c -> {
            if (!(c.hitResult instanceof BlockHitResult hit) || !hit.getBlockPos().equals(pos))
                throw new AssertionError("Control out of reach " + pos + " hit " + c.hitResult);
        });
        ctx.getInput().pressMouse(InputConstants.MOUSE_BUTTON_RIGHT);
        ctx.waitTicks(10);
        var text = ctx.computeOnClient(c -> String.join(" ", messages));
        if (!text.contains(feedback)) throw new AssertionError("No click feedback " + feedback + " at " + pos + " got " + text);
        System.out.println("PROTEUS_CLICK " + pos + " " + feedback);
    }

    private static void photograph(ClientGameTestContext ctx, String name) {
        ctx.runOnClient(c -> { if (!c.gui.hud.isHidden()) c.gui.hud.toggle(); });
        ctx.waitTicks(5);
        System.out.println("PROTEUS_PHOTO " + ctx.takeScreenshot(TestScreenshotOptions.of(name)
            .disableCounterPrefix().withSize(1600, 1000)));
        ctx.runOnClient(c -> { if (c.gui.hud.isHidden()) c.gui.hud.toggle(); });
    }

    private void race(ClientGameTestContext ctx, TestServerContext server,
                      String policy, int offset, boolean replay, String expected) {
        command(server, "policy " + policy);
        command(server, "offset " + offset);
        command(server, "replay " + (replay ? "on" : "off"));
        ctx.waitTicks(4);
        ctx.runOnClient(c -> messages.clear());
        command(server, "run");
        ctx.waitFor(c -> messages.stream().anyMatch(m -> m.startsWith("Shares owned ")), 600);
        String report = ctx.computeOnClient(c -> String.join(" ", messages));
        int shares = expected.equals("FILL") ? 100 : 0;
        int naive = replay ? 2 * shares : shares;
        if (!report.contains("result: " + expected + " -")
                || !report.contains("MATCH rose at +32, CANCEL at +" + (32 + offset))
                || !report.contains("Reference " + shares + " OK")
                || !report.contains("Sequence only 0 " + (shares > 0 ? "WRONG" : "OK"))
                || !report.contains("No dedup " + naive + (naive == shares ? " OK" : " WRONG")))
            throw new AssertionError("Expected " + expected + ", observed " + report);
        System.out.println("PROTEUS_TRIAL " + policy + " " + offset + " " + replay + " " + report);
    }

    @Override public void runTest(ClientGameTestContext ctx) {
        ClientReceiveMessageEvents.GAME.register((message, overlay) -> messages.add(message.getString()));
        ctx.runOnClient(c -> {
            c.options.renderDistance().set(12);
            c.options.cloudStatus().set(CloudStatus.OFF);
            c.options.guiScale().set(2);
        });
        try (var world = ctx.worldBuilder().setUseConsistentSettings(false).adjustSettings(w -> {
            w.setSeed("15");
            w.setName("Proteus");
            w.setWorldType(w.getNormalPresetList().stream().filter(t -> t.preset().is(WorldPresets.FLAT))
                .findFirst().orElseThrow());
            w.setGenerateStructures(false);
            w.setGameMode(WorldCreationUiState.SelectedGameMode.CREATIVE);
            w.setAllowCommands(true);
            w.setDifficulty(Difficulty.PEACEFUL);
        }).create()) {
            var server = world.getServer();
            if (!server.computeOnServer(s -> s.overworld().isFlat())) throw new AssertionError("Expected flat world");
            server.runCommand("time set 17300");
            server.runCommand("weather clear");
            ctx.waitTicks(20);
            // The preset uses four layers starting at the bottom of the world.
            int y = server.computeOnServer(s -> s.overworld().getMinY() + 4);
            var obstruction = new BlockPos(4, y, 8);
            server.runOnServer(s -> s.overworld().setBlockAndUpdate(obstruction, Blocks.DIAMOND_BLOCK.defaultBlockState()));
            dispatch(server, "build", false);
            server.runOnServer(s -> {
                if (!s.overworld().getBlockState(obstruction).is(Blocks.DIAMOND_BLOCK))
                    throw new AssertionError("Builder overwrote an occupied site");
                s.overworld().removeBlock(obstruction, false);
            });
            command(server, "build");
            ctx.waitFor(c -> messages.stream().anyMatch(m -> m.startsWith("Proteus installation ready")), 600);
            command(server, "view");
            ctx.waitTicks(65);
            world.getConnection().waitForChunksRender(false, 1200);
            ctx.waitTicks(35);
            photograph(ctx, "floor");
            command(server, "desk");
            ctx.waitTicks(65);
            world.getConnection().waitForChunksRender(false, 1200);
            race(ctx, server, "fill", 0, false, "FILL");
            photograph(ctx, "fill");
            command(server, "view");
            ctx.waitTicks(110);
            world.getConnection().waitForChunksRender(false, 1200);
            photograph(ctx, "lit");
            command(server, "board");
            ctx.waitTicks(45);
            photograph(ctx, "wire");
            race(ctx, server, "cancel", 0, false, "CANCEL");
            photograph(ctx, "cancel");
            race(ctx, server, "cancel", 1, true, "FILL");
            photograph(ctx, "replay");
            command(server, "desk");
            ctx.waitTicks(35);
            photograph(ctx, "position");
            race(ctx, server, "fill", -1, false, "CANCEL");
            // Use real mouse clicks, with no setting or run commands between them.
            click(ctx, new BlockPos(-1, y + 3, 29), "cancel wins ties");
            click(ctx, new BlockPos(-2, y + 3, 29), "Arrival gap 0 clocks");
            click(ctx, new BlockPos(1, y + 3, 29), "Replay on");
            click(ctx, new BlockPos(0, y + 3, 29), "is programming both chips");
            ctx.waitFor(c -> messages.stream().anyMatch(m -> m.contains("result: CANCEL -")), 600);
            command(server, "row");
            ctx.waitTicks(40);
            photograph(ctx, "row");
            click(ctx, new BlockPos(49, y + 1, -50), "fill wins ties");
            click(ctx, new BlockPos(50, y, -45), "wire ");
            command(server, "desk");
            ctx.waitTicks(15);

            BlockPos gate = new BlockPos(-114, y, -46);
            command(server, "run");
            server.runOnServer(s -> {
                var block = s.overworld().getBlockState(gate).getBlock();
                if (!BuiltInRegistries.BLOCK.getKey(block).toString().equals("proteus:cell"))
                    throw new AssertionError("Expected a real logic cell");
                s.overworld().removeBlock(gate, false);
            });
            ctx.waitFor(c -> messages.stream().anyMatch(m -> m.contains("aborted: installation")
                    || m.contains("aborted: 1 simulation")), 120);
            dispatch(server, "run", false);
            command(server, "repair");
            race(ctx, server, "fill", 0, true, "FILL");
            server.runOnServer(s -> s.getPlayerList().getPlayers().getFirst().setGameMode(GameType.SURVIVAL));
            dispatch(server, "view", false);
            System.out.println("PROTEUS_PLAYTEST_PASS");
        }
    }
}
