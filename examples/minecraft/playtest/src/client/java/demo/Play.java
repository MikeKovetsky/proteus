// SPDX-License-Identifier: Apache-2.0
package demo;

import java.nio.file.Files;
import java.nio.file.Path;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.level.storage.LevelResource;

/** Opens a dedicated single-player world only in the opt-in development client. */
public final class Play implements ClientModInitializer {
    private static final String SAVE = "Proteus";
    private static final Path DIR = Path.of("saves", SAVE).toAbsolutePath().normalize();
    private boolean launched;
    private volatile boolean buildOnce;
    private int introduction;

    @Override public void onInitializeClient() {
        if (!Boolean.getBoolean("proteus.play") || !FabricLoader.getInstance().isDevelopmentEnvironment()) return;
        if (System.getProperty("proteus.visit") != null) LaunchTest.register(DIR);
        ClientTickEvents.END_CLIENT_TICK.register(client -> {
            if (launched || !(client.gui.screen() instanceof TitleScreen title)) return;
            launched = true;
            var worlds = client.createWorldOpenFlows();
            if (Files.exists(DIR)) {
                worlds.openWorld(SAVE, client::stop);
                return;
            }
            var level = new LevelSettings("Proteus", GameType.CREATIVE,
                new LevelSettings.DifficultySettings(Difficulty.PEACEFUL, false, false),
                true, WorldDataConfiguration.DEFAULT);
            buildOnce = true;
            worlds.createFreshLevel(SAVE, level, new WorldOptions(15, false, false),
                registry -> registry.lookupOrThrow(Registries.WORLD_PRESET)
                    .getOrThrow(WorldPresets.FLAT).value().createWorldDimensions(), title);
        });
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if ((!buildOnce && introduction == 0) || server.getPlayerCount() == 0) return;
            if (!server.isSingleplayer() || !server.overworld().isFlat()
                    || !server.getWorldPath(LevelResource.ROOT).toAbsolutePath().normalize().equals(DIR))
                throw new IllegalStateException("Refusing to build outside the new Proteus save");
            var player = server.getPlayerList().getPlayers().getFirst();
            var source = player.createCommandSourceStack();
            if (buildOnce) {
                buildOnce = false;
                var rules = server.overworld().getGameRules();
                rules.set(GameRules.ADVANCE_TIME, false, server);
                rules.set(GameRules.ADVANCE_WEATHER, false, server);
                server.getCommands().performPrefixedCommand(source.withSuppressedOutput(), "time set 17300");
                server.getCommands().performPrefixedCommand(source.withCallback((ok, n) -> {
                    if (ok && n > 0) introduction = 1;
                }), "proteus build");
            } else if (++introduction == 12) {
                server.getCommands().performPrefixedCommand(source, "proteus view");
            } else if (introduction == 65) {
                server.getCommands().performPrefixedCommand(source, "proteus run");
                introduction = 0;
            }
        });
        net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents.SERVER_STOPPING.register(
                server -> introduction = 0);
    }
}
