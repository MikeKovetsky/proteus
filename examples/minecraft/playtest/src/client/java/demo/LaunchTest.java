// SPDX-License-Identifier: Apache-2.0
package demo;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.message.v1.ClientReceiveMessageEvents;
import net.minecraft.client.Minecraft;

/** Observe the normal launcher with two separate JVMs and one disposable save. */
final class LaunchTest {
    private final String visit = System.getProperty("proteus.visit");
    private final List<String> messages = new ArrayList<>();
    private int ticks;
    private boolean asked;

    static void register(Path save) {
        var test = new LaunchTest();
        boolean fresh = test.visit.equals("fresh");
        if ((!fresh && !test.visit.equals("reopen")) || (fresh ? Files.exists(save)
                : !Files.isRegularFile(save.resolve("level.dat")))) {
            throw new AssertionError("Unexpected save for " + test.visit + " visit at " + save);
        }
        ClientReceiveMessageEvents.GAME.register((message, overlay) -> test.messages.add(message.getString()));
        ClientTickEvents.END_CLIENT_TICK.register(test::tick);
    }

    private void tick(Minecraft client) {
        if (++ticks > 1800) throw new AssertionError("Launcher timeout " + messages);
        if (client.player == null || client.level == null || client.player.tickCount < 50) return;
        String text = String.join(" ", messages);
        if (visit.equals("fresh")) {
            if (!text.contains("Reference 100 OK") || !text.contains("[Row 15]")) return;
            if (!client.player.getAbilities().flying) throw new AssertionError("No flight after overview");
            if (!asked) {
                client.getConnection().sendCommand("proteus offset 5");
                client.getConnection().sendCommand("proteus policy cancel");
                client.getConnection().sendCommand("proteus replay on");
                asked = true;
                return;
            }
            if (!text.contains("Replay on") || client.player.tickCount < 245) return;
        } else {
            if (!asked) {
                client.getConnection().sendCommand("proteus status");
                asked = true;
            }
            if (!text.contains("19405 simulation blocks, intact.")) return;
            if (text.contains("Building two Proteus") || !text.contains("cancel wins ties, gap +5, replay on"))
                throw new AssertionError("Wrong state after reopening " + text);
        }
        System.out.println("PROTEUS_LAUNCH_PASS " + visit);
        client.stop();
    }
}
