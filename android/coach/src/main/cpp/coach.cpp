// The coach's model on the device: load one GGUF, answer one conversation at a time, stream the
// answer back to Java a piece at a time. Follows llama.cpp v1.2.0's own examples/simple-chat.
#include <jni.h>
#include <android/log.h>
#include <string>
#include <vector>
#include "llama.h"

#define LOG(...) __android_log_print(ANDROID_LOG_INFO, "coach", __VA_ARGS__)

namespace {
struct Engine {
    llama_model * model = nullptr;
    llama_context * ctx = nullptr;
    const llama_vocab * vocab = nullptr;
    llama_batch_ext * batch = nullptr;
    int n_batch = 0;
};

std::string jstr(JNIEnv * env, jstring s) {
    if (!s) return "";
    const char * c = env->GetStringUTFChars(s, nullptr);
    std::string out(c);
    env->ReleaseStringUTFChars(s, c);
    return out;
}

// Evaluate tokens at consecutive positions from pos0, in batches of at most n_batch; logits only
// for the very last token.
int feed(Engine * e, const llama_token * toks, int n, llama_pos pos0) {
    for (int start = 0; start < n; start += e->n_batch) {
        int len = std::min(e->n_batch, n - start);
        llama_batch_ext_clear(e->batch);
        for (int i = 0; i < len; i++) {
            int32_t idx = llama_batch_ext_add_token(e->batch, 0, toks[start + i]);
            llama_pos p = pos0 + start + i;
            llama_batch_ext_set_pos(e->batch, idx, &p);
        }
        if (start + len == n) llama_batch_ext_set_output_logits(e->batch, len - 1, true);
        int r = llama_process(e->ctx, LLAMA_PROCESS_TYPE_DECODE, e->batch);
        if (r != 0) return r;
    }
    return 0;
}
}  // namespace

extern "C" JNIEXPORT jlong JNICALL
Java_bau_coach_Llm_load(JNIEnv * env, jclass, jstring path, jint n_ctx, jint threads) {
    llama_log_set([](enum ggml_log_level level, const char * text, void *) {
        if (level >= GGML_LOG_LEVEL_WARN) __android_log_print(ANDROID_LOG_WARN, "llama", "%s", text);
    }, nullptr);
    llama_backend_init();
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    std::string p = jstr(env, path);
    llama_model * model = llama_model_load_from_file(p.c_str(), mp);
    if (!model) return 0;
    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = n_ctx;
    cp.n_batch = 512;
    cp.n_threads = threads;
    cp.n_threads_batch = threads;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) { llama_model_free(model); return 0; }
    auto * e = new Engine();
    e->model = model;
    e->ctx = ctx;
    e->vocab = llama_model_get_vocab(model);
    e->batch = llama_batch_ext_init(ctx);
    e->n_batch = 512;
    LOG("model loaded: ctx %d, threads %d", n_ctx, threads);
    return reinterpret_cast<jlong>(e);
}

extern "C" JNIEXPORT void JNICALL
Java_bau_coach_Llm_free(JNIEnv *, jclass, jlong h) {
    auto * e = reinterpret_cast<Engine *>(h);
    if (!e) return;
    llama_batch_ext_free(e->batch);
    llama_free(e->ctx);
    llama_model_free(e->model);
    delete e;
}

// One answer: the whole conversation (roles and texts) through the model's own chat template, a
// fresh memory each time; each piece goes to sink.piece(byte[]), which returns false to stop.
// Returns the number of tokens made, or -1 template, -2 too long, -3 tokenize, -4 decode.
extern "C" JNIEXPORT jint JNICALL
Java_bau_coach_Llm_generate(JNIEnv * env, jclass, jlong h, jobjectArray roles, jobjectArray texts,
                            jint max_tokens, jfloat temp, jobject sink) {
    auto * e = reinterpret_cast<Engine *>(h);
    if (!e) return -1;
    jsize n = env->GetArrayLength(roles);
    std::vector<std::string> rs(n), ts(n);
    std::vector<llama_chat_message> msgs(n);
    for (jsize i = 0; i < n; i++) {
        rs[i] = jstr(env, (jstring) env->GetObjectArrayElement(roles, i));
        ts[i] = jstr(env, (jstring) env->GetObjectArrayElement(texts, i));
    }
    for (jsize i = 0; i < n; i++) msgs[i] = {rs[i].c_str(), ts[i].c_str()};

    const char * tmpl = llama_model_chat_template(e->model, nullptr);
    std::vector<char> buf(8192);
    int len = llama_chat_apply_template(tmpl, msgs.data(), msgs.size(), true, buf.data(), buf.size());
    if (len > (int) buf.size()) {
        buf.resize(len);
        len = llama_chat_apply_template(tmpl, msgs.data(), msgs.size(), true, buf.data(), buf.size());
    }
    if (len < 0) return -1;
    std::string prompt(buf.data(), len);

    int nt = -llama_tokenize(e->vocab, prompt.c_str(), prompt.size(), nullptr, 0, true, true);
    if (nt <= 0) return -3;
    std::vector<llama_token> toks(nt);
    if (llama_tokenize(e->vocab, prompt.c_str(), prompt.size(), toks.data(), nt, true, true) < 0) return -3;
    int n_ctx = (int) llama_n_ctx(e->ctx);
    if (nt + max_tokens > n_ctx) return -2;

    llama_memory_clear(llama_get_memory(e->ctx), true);
    llama_sampler * smpl = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(smpl, llama_sampler_init_top_k(40));
    llama_sampler_chain_add(smpl, llama_sampler_init_min_p(0.05f, 1));
    llama_sampler_chain_add(smpl, llama_sampler_init_temp(temp));
    llama_sampler_chain_add(smpl, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));

    jclass cls = env->GetObjectClass(sink);
    jmethodID piece = env->GetMethodID(cls, "piece", "([B)Z");
    if (feed(e, toks.data(), nt, 0) != 0) { llama_sampler_free(smpl); return -4; }
    int made = 0;
    llama_pos pos = nt;
    while (made < max_tokens) {
        llama_token t = llama_sampler_sample(smpl, e->ctx, -1);
        if (llama_vocab_is_eog(e->vocab, t)) break;
        char pb[256];
        int pn = llama_token_to_piece(e->vocab, t, pb, sizeof(pb), 0, false);
        made++;
        if (pn > 0) {
            jbyteArray arr = env->NewByteArray(pn);
            env->SetByteArrayRegion(arr, 0, pn, reinterpret_cast<jbyte *>(pb));
            jboolean go = env->CallBooleanMethod(sink, piece, arr);
            env->DeleteLocalRef(arr);
            if (!go) break;
        }
        if (feed(e, &t, 1, pos) != 0) { llama_sampler_free(smpl); return -4; }
        pos++;
    }
    llama_sampler_free(smpl);
    return made;
}
