package proteus;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.util.ArrayList;
import java.util.List;

/** The three program images shipped as classpath resources, and image header parsing. */
public final class Programs {
    private Programs() {}

    private static byte[] fill;
    private static byte[] cancel;
    private static byte[] racer;

    /** Venue image. Fill priority and cancel priority differ only in the tie row. */
    public static synchronized byte[] venue(boolean cancelFirst) {
        if (fill == null) {
            fill = resource("fill");
            cancel = resource("cancel");
        }
        return (cancelFirst ? cancel : fill).clone();
    }

    public static synchronized byte[] racer() {
        if (racer == null) {
            racer = resource("racer");
        }
        return racer.clone();
    }

    public static byte[] resource(String name) {
        try (InputStream in = Programs.class.getResourceAsStream("/proteus/" + name)) {
            if (in == null) {
                throw new IllegalStateException("missing resource /proteus/" + name);
            }
            return in.readAllBytes();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** Byte offset of entry 0, from the header described in docs/isa.md section 3.2. */
    public static int entryOffset(byte[] image) {
        int machines = image[0] & 0x7f;
        int off = 1 + 16 * machines;
        if ((image[0] & 0x80) != 0) {
            off += 1 + 3 * (image[off] & 255);
        }
        return off + 2;
    }

    public static int entryCount(byte[] image) {
        int off = entryOffset(image) - 2;
        return (image[off] & 255) | (image[off + 1] & 255) << 8;
    }

    /** Table rows whose encoded bytes differ between two images with the same header. */
    public static List<Integer> changedRows(byte[] a, byte[] b) {
        int base = entryOffset(a);
        if (a.length != b.length || base != entryOffset(b)) {
            throw new IllegalArgumentException("images have different layouts");
        }
        List<Integer> rows = new ArrayList<>();
        for (int i = 0; i < a.length; i++) {
            if (a[i] != b[i]) {
                if (i < base) {
                    throw new IllegalArgumentException("images differ in the header at byte " + i);
                }
                int row = (i - base) / 8;
                if (!rows.contains(row)) {
                    rows.add(row);
                }
            }
        }
        return rows;
    }
}
