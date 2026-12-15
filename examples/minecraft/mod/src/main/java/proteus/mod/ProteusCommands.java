package proteus.mod;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import java.util.function.ToIntBiFunction;
import net.minecraft.ChatFormatting;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.ClickEvent;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.level.ServerPlayer;

/**
 * /proteus build | run | policy fill|cancel | offset &lt;-16..16&gt; | replay on|off | view | board | desk |
 * status | repair. Build and repair need operator permission.
 */
final class ProteusCommands {
    private ProteusCommands() {}

    static void register(CommandDispatcher<CommandSourceStack> d) {
        Demo demo = Demo.get();
        d.register(Commands.literal("proteus")
                .executes(c -> help(c.getSource()))
                .then(Commands.literal("build").requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS))
                        .executes(c -> demo.build(c.getSource().getLevel(), out(c.getSource()))))
                .then(Commands.literal("repair").requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS))
                        .executes(c -> demo.repair(out(c.getSource()))))
                .then(Commands.literal("run").executes(c -> demo.run(out(c.getSource()))))
                .then(Commands.literal("status").executes(c -> demo.status(out(c.getSource()))))
                .then(Commands.literal("policy")
                        .then(Commands.literal("fill").executes(c -> demo.policy(false, out(c.getSource()))))
                        .then(Commands.literal("cancel").executes(c -> demo.policy(true, out(c.getSource())))))
                .then(Commands.literal("offset")
                        .then(Commands.argument("clocks", IntegerArgumentType.integer(-16, 16))
                                .executes(c -> demo.offset(IntegerArgumentType.getInteger(c, "clocks"), out(c.getSource())))))
                .then(Commands.literal("replay")
                        .then(Commands.literal("on").executes(c -> demo.replay(true, out(c.getSource()))))
                        .then(Commands.literal("off").executes(c -> demo.replay(false, out(c.getSource())))))
                .then(Commands.literal("view").executes(c -> player(c, demo::view)))
                .then(Commands.literal("row").executes(c -> player(c, demo::row)))
                .then(Commands.literal("board").executes(c -> player(c, demo::board)))
                .then(Commands.literal("desk").executes(c -> player(c, demo::desk))));
    }

    private static int player(CommandContext<CommandSourceStack> c, ToIntBiFunction<ServerPlayer, Demo.Feedback> f) {
        ServerPlayer p = c.getSource().getPlayer();
        if (p == null) {
            c.getSource().sendFailure(Component.literal("Only a player can be moved."));
            return 0;
        }
        return f.applyAsInt(p, out(c.getSource()));
    }

    private static int help(CommandSourceStack s) {
        s.sendSuccess(() -> Component.literal("/proteus build | run | policy fill|cancel | offset <-16..16> | replay on|off | view | board | row | desk | status | repair")
                .withStyle(ChatFormatting.GOLD), false);
        s.sendSuccess(ProteusCommands::navigation, false);
        return 1;
    }

    static Component navigation() {
        MutableComponent links = Component.literal("Open chat   ").withStyle(ChatFormatting.GRAY);
        for (String[] item : new String[][]{{"Desk", "desk"}, {"Chips", "view"}, {"Row 15", "row"},
                {"Ledger", "board"}, {"Run", "run"}}) {
            links.append(Component.literal("[" + item[0] + "] ").withStyle(style -> style
                    .withColor(ChatFormatting.AQUA).withClickEvent(new ClickEvent.RunCommand("/proteus " + item[1]))));
        }
        return links;
    }

    static Demo.Feedback out(CommandSourceStack s) {
        return new Demo.Feedback() {
            @Override
            public void ok(String m) {
                s.sendSuccess(() -> Component.literal(m).withStyle(ChatFormatting.GRAY), false);
            }

            @Override
            public void fail(String m) {
                s.sendFailure(Component.literal(m));
            }
        };
    }
}
