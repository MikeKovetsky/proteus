package proteus.mod;

import com.mojang.math.Transformation;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.Brightness;
import net.minecraft.world.entity.Display;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.phys.AABB;
import org.joml.Quaternionf;
import org.joml.Vector3f;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Floating text panels (vanilla text display entities) tagged {@code proteus} and
 * {@code proteus:<id>}. Text display setters are private in 26.3, so they are reached by name;
 * the game is unobfuscated. If that fails the panels stay blank and chat still reports results.
 */
final class Displays {
    private static final Logger LOG = LoggerFactory.getLogger("proteus");
    static final String TAG = "proteus";

    private static Method setText;
    private static Method setLineWidth;
    private static Method setBackground;
    private static Method setBillboard;
    private static Method setTransformation;
    private static Method setViewRange;
    private static Method setBrightness;
    private static boolean ready;
    private static boolean failed;

    record Spec(String id, double x, double y, double z, float scale, Display.BillboardConstraints billboard, int width) {}

    private final ServerLevel level;
    private final Map<String, Spec> specs = new HashMap<>();
    private final Map<String, Display.TextDisplay> live = new HashMap<>();
    private final Map<String, Component> text = new HashMap<>();
    private final Map<String, String> shown = new HashMap<>();

    Displays(ServerLevel level) {
        this.level = level;
        reflect();
    }

    private static synchronized void reflect() {
        if (ready || failed) {
            return;
        }
        try {
            Class<?> t = Display.TextDisplay.class;
            setText = t.getDeclaredMethod("setText", Component.class);
            setLineWidth = t.getDeclaredMethod("setLineWidth", int.class);
            setBackground = t.getDeclaredMethod("setBackgroundColor", int.class);
            setBillboard = Display.class.getDeclaredMethod("setBillboardConstraints", Display.BillboardConstraints.class);
            setTransformation = Display.class.getDeclaredMethod("setTransformation", Transformation.class);
            setViewRange = Display.class.getDeclaredMethod("setViewRange", float.class);
            setBrightness = Display.class.getDeclaredMethod("setBrightnessOverride", Brightness.class);
            for (Method m : List.of(setText, setLineWidth, setBackground, setBillboard, setTransformation, setViewRange, setBrightness)) {
                m.setAccessible(true);
            }
            ready = true;
        } catch (ReflectiveOperationException | RuntimeException e) {
            failed = true;
            LOG.warn("[proteus] text panels disabled: {}", e.toString());
        }
    }

    void define(String id, double x, double y, double z, float scale, Display.BillboardConstraints billboard, int width) {
        specs.put(id, new Spec(id, x, y, z, scale, billboard, width));
    }

    void set(String id, Component c) {
        text.put(id, c);
    }

    /** Removes every proteus panel inside the box (loaded chunks only). */
    void clear(AABB box) {
        for (Entity e : level.getEntities((Entity) null, box, e -> e.entityTags().contains(TAG))) {
            e.discard();
        }
        live.clear();
        shown.clear();
    }

    /** Spawns missing panels whose chunk has entities loaded, and pushes changed text. */
    void update() {
        if (!ready) {
            return;
        }
        for (Spec s : specs.values()) {
            Display.TextDisplay e = live.get(s.id);
            if (e == null || e.isRemoved()) {
                e = locate(s);
                if (e == null) {
                    continue;
                }
                live.put(s.id, e);
                shown.remove(s.id);
            }
            Component c = text.get(s.id);
            if (c == null) {
                continue;
            }
            String key = c.toString();
            if (!key.equals(shown.get(s.id))) {
                try {
                    setText.invoke(e, c);
                    shown.put(s.id, key);
                } catch (ReflectiveOperationException ex) {
                    LOG.warn("[proteus] could not set panel text: {}", ex.toString());
                    ready = false;
                    return;
                }
            }
        }
    }

    private Display.TextDisplay locate(Spec s) {
        int cx = (int) Math.floor(s.x) >> 4;
        int cz = (int) Math.floor(s.z) >> 4;
        if (!level.areEntitiesLoaded(ChunkPos.pack(cx, cz))) {
            return null;
        }
        String tag = TAG + ":" + s.id;
        AABB box = new AABB(s.x - 1, s.y - 1, s.z - 1, s.x + 1, s.y + 1, s.z + 1);
        Display.TextDisplay found = null;
        for (Entity e : level.getEntities((Entity) null, box, e -> e.entityTags().contains(tag))) {
            if (found == null && e instanceof Display.TextDisplay t) {
                found = t;
            } else {
                e.discard();
            }
        }
        if (found != null) {
            return found;
        }
        Display.TextDisplay e = new Display.TextDisplay(EntityTypes.TEXT_DISPLAY, level);
        e.setPos(s.x, s.y, s.z);
        e.addTag(TAG);
        e.addTag(tag);
        try {
            setBillboard.invoke(e, s.billboard);
            setLineWidth.invoke(e, s.width);
            setBackground.invoke(e, 0xED0B1020);
            setViewRange.invoke(e, 6f);
            setBrightness.invoke(e, Brightness.FULL_BRIGHT);
            setTransformation.invoke(e, new Transformation(new Vector3f(), new Quaternionf(),
                    new Vector3f(s.scale, s.scale, s.scale), new Quaternionf()));
        } catch (ReflectiveOperationException ex) {
            LOG.warn("[proteus] could not configure panel: {}", ex.toString());
        }
        level.addFreshEntity(e);
        return e;
    }
}
