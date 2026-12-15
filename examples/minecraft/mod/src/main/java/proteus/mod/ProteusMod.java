package proteus.mod;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;

/** Registers the installation's blocks, the /proteus command and the per-tick driver. */
public final class ProteusMod implements ModInitializer {
    @Override
    public void onInitialize() {
        ProteusBlocks.register();
        ServerLifecycleEvents.SERVER_STARTED.register(s -> Demo.get().start(s));
        ServerLifecycleEvents.SERVER_STOPPING.register(s -> Demo.get().stop(s));
        ServerTickEvents.END_SERVER_TICK.register(s -> Demo.get().tick(s));
        CommandRegistrationCallback.EVENT.register((dispatcher, context, env) -> ProteusCommands.register(dispatcher));
    }
}
