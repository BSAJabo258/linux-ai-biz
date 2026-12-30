package bau.coach;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** The model on the tablet: llama.cpp through coach.cpp. One model, used from one thread. */
final class Llm {
    static { System.loadLibrary("coach"); }

    /** Receives each piece of text as it is made; return false to stop. */
    interface Sink { boolean piece(byte[] utf8); }

    /** Text so far, every time a piece arrives (whole characters only). */
    interface Stream { boolean text(String soFar); }

    static native long load(String path, int nCtx, int threads);
    static native void free(long handle);
    static native int generate(long handle, String[] roles, String[] texts, int maxTokens, float temp, Object sink);

    static String error(int code) {
        switch (code) {
            case -1: return "the model has no chat template";
            case -2: return "the conversation is too long for the model's memory";
            case -3: return "the text could not be read into tokens";
            case -4: return "the model stopped with an error";
            default: return "error " + code;
        }
    }

    /** Runs the model on the messages and streams the reply; returns the whole reply. */
    static String run(long handle, List<String[]> msgs, int maxTokens, float temp, Stream out) {
        String[] roles = new String[msgs.size()];
        String[] texts = new String[msgs.size()];
        for (int i = 0; i < msgs.size(); i++) { roles[i] = msgs.get(i)[0]; texts[i] = msgs.get(i)[1]; }
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        String[] last = {""};
        int n = generate(handle, roles, texts, maxTokens, temp, (Sink) b -> {
            all.write(b, 0, b.length);
            byte[] a = all.toByteArray();
            last[0] = new String(a, 0, whole(a), StandardCharsets.UTF_8);
            return out == null || out.text(last[0]);
        });
        if (n < 0) throw new IllegalStateException(error(n));
        return new String(all.toByteArray(), StandardCharsets.UTF_8).trim();
    }

    /** Length of the bytes that end on a whole UTF-8 character (a piece may split one). */
    static int whole(byte[] a) {
        int n = a.length;
        for (int back = 1; back <= Math.min(3, n); back++) {
            int b = a[n - back] & 0xFF;
            if ((b & 0xC0) == 0x80) continue;           // continuation byte: keep looking back
            int need = b >= 0xF0 ? 4 : b >= 0xE0 ? 3 : b >= 0xC0 ? 2 : 1;
            return need > back ? n - back : n;
        }
        return n;
    }

    private Llm() {}
}
