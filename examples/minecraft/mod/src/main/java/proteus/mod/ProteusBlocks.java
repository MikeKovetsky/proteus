package proteus.mod;

import java.util.function.Function;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.block.state.properties.IntegerProperty;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.phys.BlockHitResult;

/**
 * Every block the installation manages. Identity properties (kind, group, lane, color, role) say
 * which netlist element or signal a block stands for; the integrity sweep compares them with the
 * layout, so removing or swapping a block is detected and blocks the next run.
 */
public final class ProteusBlocks {
    private ProteusBlocks() {}

    public static final BooleanProperty LIT = BooleanProperty.create("lit");
    /** 0..9 gate ops in netlist order, 10 rising flop, 11 falling flop. */
    public static final IntegerProperty KIND = IntegerProperty.create("kind", 0, 11);
    /** 0 empty word, 1 data, 2 accessed on the last clock, 3 data in the tie-policy row. */
    public static final IntegerProperty STATE = IntegerProperty.create("state", 0, 3);
    public static final IntegerProperty GROUP = IntegerProperty.create("group", 0, 2);
    public static final IntegerProperty LANE = IntegerProperty.create("lane", 0, 7);
    public static final IntegerProperty COLOR = IntegerProperty.create("color", 0, 2);
    public static final IntegerProperty ROLE = IntegerProperty.create("role", 0, 5);
    public static final IntegerProperty VALUE = IntegerProperty.create("value", 0, 32);

    public static final int ROLE_RUN = 0;
    public static final int ROLE_POLICY = 1;
    public static final int ROLE_REPLAY = 2;
    public static final int ROLE_MINUS = 3;
    public static final int ROLE_PLUS = 4;
    public static final int ROLE_VIEW = 5;

    public static Block CELL;
    public static Block MEMORY;
    public static Block PAD;
    public static Block LANE_BLOCK;
    public static Block LAMP;
    public static Block CONTROL;
    public static Block DIAL;
    public static Block MARKER;

    /** A managed block that knows its identity property and display property. */
    public static class Managed extends Block {
        private final IntegerProperty identity;
        private final boolean hasLit;

        Managed(Properties p, IntegerProperty identity, boolean hasLit) {
            super(p);
            this.identity = identity;
            this.hasLit = hasLit;
            BlockState s = stateDefinition.any();
            if (hasLit) {
                s = s.setValue(LIT, false);
            }
            registerDefaultState(s);
        }

        @Override
        protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
            // Called from the Block constructor, before fields are set: add every property this
            // class may carry, based on the static wiring below.
            Wiring w = PENDING.get();
            if (w.identity != null) {
                builder.add(w.identity);
            }
            if (w.lit) {
                builder.add(LIT);
            }
            if (w.state) {
                builder.add(STATE);
            }
            if (w.value) {
                builder.add(VALUE);
            }
        }

        public IntegerProperty identity() {
            return identity;
        }

        public boolean hasLit() {
            return hasLit;
        }

        @Override
        protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
            if (this == CONTROL || this == DIAL || this == MARKER || this == CELL || this == MEMORY) {
                if (!level.isClientSide() && level instanceof ServerLevel server && player instanceof ServerPlayer sp) {
                    Demo.get().onUse(server, pos, state, sp);
                }
                return InteractionResult.SUCCESS;
            }
            return super.useWithoutItem(state, level, pos, player, hit);
        }
    }

    private record Wiring(IntegerProperty identity, boolean lit, boolean state, boolean value) {}

    private static final ThreadLocal<Wiring> PENDING = new ThreadLocal<>();

    private static Block register(String name, Wiring wiring, Function<BlockBehaviour.Properties, BlockBehaviour.Properties> props) {
        ResourceKey<Block> key = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath("proteus", name));
        BlockBehaviour.Properties p = props.apply(BlockBehaviour.Properties.of().setId(key)
                .strength(0.4f, 6.0f).noLootTable().pushReaction(PushReaction.IMMOVEABLE));
        PENDING.set(wiring);
        try {
            Block b = new Managed(p, wiring.identity, wiring.lit);
            return Registry.register(BuiltInRegistries.BLOCK, key, b);
        } finally {
            PENDING.remove();
        }
    }

    private static boolean lit(BlockState s) {
        return s.hasProperty(LIT) && s.getValue(LIT);
    }

    public static void register() {
        CELL = register("cell", new Wiring(KIND, true, false, false),
                p -> p.sound(SoundType.METAL).emissiveRendering(ProteusBlocks::lit));
        MEMORY = register("memory", new Wiring(null, false, true, false),
                p -> p.sound(SoundType.AMETHYST).emissiveRendering(s -> s.getValue(STATE) >= 2));
        PAD = register("pad", new Wiring(GROUP, true, false, false),
                p -> p.sound(SoundType.COPPER).emissiveRendering(ProteusBlocks::lit).lightLevel(s -> 4));
        LANE_BLOCK = register("lane", new Wiring(LANE, true, false, false),
                p -> p.sound(SoundType.GLASS).emissiveRendering(ProteusBlocks::lit));
        LAMP = register("lamp", new Wiring(COLOR, true, false, false),
                p -> p.sound(SoundType.GLASS).emissiveRendering(ProteusBlocks::lit).lightLevel(s -> lit(s) ? 15 : 2));
        CONTROL = register("control", new Wiring(ROLE, true, false, false),
                p -> p.sound(SoundType.LODESTONE).emissiveRendering(s -> true).lightLevel(s -> 6));
        DIAL = register("dial", new Wiring(null, false, false, true),
                p -> p.sound(SoundType.LODESTONE).emissiveRendering(s -> true).lightLevel(s -> 6));
        MARKER = register("marker", new Wiring(null, false, false, false),
                p -> p.sound(SoundType.NETHERITE_BLOCK).emissiveRendering(s -> true).lightLevel(s -> 10).strength(-1f, 3600000f));
    }
}
