/* Android gives apps no OpenSSL, but it has encryption of its own, which it keeps up to date by itself. Only Java and Kotlin can
   reach it, so the Kotlin file of a library brings a small class (codi_safety.kt) that this part calls. It never touches the
   connection: it turns bytes into other bytes, and everything about waiting, limits and lost connections stays here.
   The numbers are places in tables that the JNI specification fixes for good. */
typedef const void *const *ct_jvm;
#define CT_JNI(env, n, ret, ...) ((ret (*)(ct_jvm *, ##__VA_ARGS__))(*(env))[n])
static struct { ct_jvm *vm; void *way, *object, *bytes, *invoke; } ct_java; static pthread_key_t ct_java_key;
static _Thread_local char ct_java_why[400];
static void ct_java_leave(void *env) { (void)env; ((int32_t (*)(ct_jvm *))(*ct_java.vm)[5])(ct_java.vm); }
/* Called once, when Kotlin loads the library. */
#define CT_JAVA_START
static void ct_java_start(ct_jvm *env, void *way) {
  if (!way || ct_java.way || pthread_key_create(&ct_java_key, ct_java_leave)) return;
  void *a = CT_JNI(env, 6, void *, const char *)(env, "java/lang/Object"), *b = CT_JNI(env, 6, void *, const char *)(env, "[B"), *c = CT_JNI(env, 6, void *, const char *)(env, "java/lang/reflect/InvocationHandler"); if (!a || !b || !c) return;
  ct_java.invoke = CT_JNI(env, 33, void *, void *, const char *, const char *)(env, c, "invoke", "(Ljava/lang/Object;Ljava/lang/reflect/Method;[Ljava/lang/Object;)Ljava/lang/Object;");
  ct_java.object = CT_JNI(env, 21, void *, void *)(env, a); ct_java.bytes = CT_JNI(env, 21, void *, void *)(env, b);
  if (ct_java.invoke && ct_java.object && ct_java.bytes && !CT_JNI(env, 219, int32_t, ct_jvm **)(env, &ct_java.vm)) ct_java.way = CT_JNI(env, 21, void *, void *)(env, way);
}
/* Threads that Codi started are made known to Java when they first need it, and say goodbye when they end. */
static ct_jvm *ct_java_env(void) {
  ct_jvm *env = NULL; if (!ct_java.way) return NULL;
  if (!((int32_t (*)(ct_jvm *, ct_jvm **, int32_t))(*ct_java.vm)[6])(ct_java.vm, &env, 0x10006)) return env;
  if (((int32_t (*)(ct_jvm *, ct_jvm **, void *))(*ct_java.vm)[4])(ct_java.vm, &env, NULL)) return NULL;
  pthread_setspecific(ct_java_key, env); return env;
}
/* What a call gives: a status, bytes for the other side, and bytes for this side or a reason. `all` holds both, from malloc. */
enum { CT_SAID_MORE, CT_SAID_DONE, CT_SAID_NO, CT_SAID_END, CT_SAID_LAST };
typedef struct { int status; char *all, *out, *rest; int64_t out_len, rest_len; } ct_said;
/* Calls the Kotlin side. A part with a length below zero becomes null. Gives something Java holds in `made`, if that is the answer. */
static ct_said ct_java_call(void *on, char what, int count, const ct_text *parts, void **made) {
  ct_said r = { CT_SAID_NO }; ct_jvm *env = ct_java_env(); if (!env || CT_JNI(env, 19, int32_t, int32_t)(env, 16)) return r;
  void *list = CT_JNI(env, 172, void *, int32_t, void *, void *)(env, count + 1, ct_java.object, NULL); bool ok = list;
  for (int i = 0; ok && i <= count; i++) {
    ct_text p = i ? parts[i - 1] : (ct_text){ &what, 1, 0 }; if (p.len < 0) continue;
    void *b = p.len < 1 << 30 ? CT_JNI(env, 176, void *, int32_t)(env, (int32_t)p.len) : NULL; if (!(ok = b)) break;
    if (p.len) CT_JNI(env, 208, void, void *, int32_t, int32_t, const void *)(env, b, 0, (int32_t)p.len, p.p); CT_JNI(env, 174, void, void *, int32_t, void *)(env, list, i, b);
  }
  void *in[3] = { on, NULL, list }, *a = ok ? CT_JNI(env, 36, void *, void *, void *, const void *)(env, ct_java.way, ct_java.invoke, in) : NULL;
  if (CT_JNI(env, 228, uint8_t)(env)) CT_JNI(env, 17, void)(env);
  else if (a && !CT_JNI(env, 32, uint8_t, void *, void *)(env, a, ct_java.bytes)) { if (made && (*made = CT_JNI(env, 21, void *, void *)(env, a))) r.status = CT_SAID_DONE; }
  else if (a) {
    int32_t n = CT_JNI(env, 171, int32_t, void *)(env, a); unsigned char *b = n >= 5 ? malloc((size_t)n + 1) : NULL;
    if (b) { CT_JNI(env, 200, void, void *, int32_t, int32_t, void *)(env, a, 0, n, b); int64_t k = (int64_t)b[1] << 24 | b[2] << 16 | b[3] << 8 | b[4]; if (k <= n - 5) { b[n] = 0; r = (ct_said){ b[0], (char *)b, (char *)b + 5, (char *)b + 5 + k, k, n - 5 - k }; } else free(b); }
  }
  CT_JNI(env, 20, void *, void *)(env, NULL); return r;
}
static void ct_java_drop(void *held) { ct_jvm *env = held ? ct_java_env() : NULL; if (env) CT_JNI(env, 22, void, void *)(env, held); }
static void ct_java_note(ct_said *s) { size_t n = s->rest_len < 399 ? (size_t)s->rest_len : 399; if (s->rest) memcpy(ct_java_why, s->rest, n); ct_java_why[s->rest ? n : 0] = 0; }

static ct_text *ct_ssl_ready(void) { return ct_java.way ? NULL : ct_fail(CT_T("encryption on Android needs the Kotlin file that `--kotlin` writes")); }
static const char *ct_ssl_why(const char *otherwise) { return ct_java_why[0] ? ct_java_why : otherwise; }
static void ct_ssl_forget(void) { ct_java_why[0] = 0; }
static ct_text *ct_two(const char *a, const char *b) { ct_text p[2] = { { a, (int64_t)strlen(a), 0 }, { b, (int64_t)strlen(b), 0 } }; return ct_fail(ct_cat(2, p)); }
static void ct_ctx_free(void *ctx) { ct_java_drop(ctx); }

/* `out` still has to be sent, and `in` was decrypted but not yet read. */
struct ct_tls { void *engine; pthread_mutex_t lock; int fd; bool broken, cut, ended; long distrust; char *out, *in; int64_t out_at, out_len, in_at, in_len; };
static void ct_tls_free(struct ct_tls *t) { if (!t) return; ct_java_drop(t->engine); pthread_mutex_destroy(&t->lock); free(t->out); if (t->in) { memset(t->in, 0, (size_t)t->in_len); free(t->in); } free(t); }
static struct ct_tls *ct_tls_hold(int fd, void *engine) { struct ct_tls *t = calloc(1, sizeof *t); if (!t) { ct_java_drop(engine); return NULL; } t->fd = fd; t->engine = engine; pthread_mutex_init(&t->lock, NULL); return t; }
/* For a call that came in. `ctx` is what `rt_certify` made. */
static struct ct_tls *ct_tls_new(int fd, void *ctx) { void *e = NULL; ct_said s = ct_java_call(ctx, 'a', 0, NULL, &e); ct_java_note(&s); free(s.all); return e ? ct_tls_hold(fd, e) : NULL; }
/* These three only while the lock is held. One call to the Kotlin side, whose bytes for the other side are put in line. */
static ct_said ct_tls_ask(struct ct_tls *t, char what, const char *data, int64_t len) {
  ct_text p = { data ? data : "", len, 0 }; ct_said s = ct_java_call(t->engine, what, 1, &p, NULL);
  if (s.out_len) {
    int64_t left = t->out_len - t->out_at; char *more = malloc((size_t)(left + s.out_len));
    if (more) { if (left) memcpy(more, t->out + t->out_at, (size_t)left); memcpy(more + left, s.out, (size_t)s.out_len); free(t->out); t->out = more; t->out_at = 0; t->out_len = left + s.out_len; } else s.status = CT_SAID_NO;
  }
  if (s.status == CT_SAID_NO) { ct_java_note(&s); t->broken = true; } return s;
}
/* Decrypts what came. False if it does not fit. */
static bool ct_tls_open(struct ct_tls *t, const char *data, int64_t len) {
  ct_said s = ct_tls_ask(t, 'd', data, len); bool ok = s.status != CT_SAID_NO; if (s.status == CT_SAID_END || s.status == CT_SAID_LAST) t->ended = true;
  if (ok && s.rest_len) { free(t->in); t->in_at = 0; t->in_len = s.rest_len; t->in = malloc((size_t)s.rest_len); if (t->in) memcpy(t->in, s.rest, (size_t)s.rest_len); else { t->in_len = 0; t->broken = true; ok = false; } memset(s.rest, 0, (size_t)s.rest_len); }
  free(s.all); return ok;
}
/* 1 when all is sent, 0 if the other side has to catch up first, and -1 if the connection is lost. */
static int ct_tls_flush(struct ct_tls *t) {
  while (t->out_at < t->out_len) {
    ssize_t n = send(t->fd, t->out + t->out_at, (size_t)(t->out_len - t->out_at), MSG_NOSIGNAL); if (n >= 0) { t->out_at += n; continue; }
    if (errno == EINTR) continue; return errno == EAGAIN || errno == EWOULDBLOCK ? 0 : -1;
  }
  return 1;
}
/* 1 when it is done, 0 if it failed, and -2 if it is not wanted any more. */
static int ct_tls_agree(struct ct_tls *t, bool serves) {
  char b[16384]; int64_t n = 0; (void)serves; ct_ssl_forget();
  for (;;) {
    if (!ct_wanted()) return -2;
    ct_said s = ct_tls_ask(t, 'h', b, n); int status = s.status; if (status == CT_SAID_NO && s.rest_len && s.rest[0] == '#') { t->distrust = strtol(s.rest + 1, NULL, 10); } free(s.all);
    /* The other side is told what is wrong, too. */
    for (int k; (k = ct_tls_flush(t)) != 1;) { if (k < 0) { t->broken = true; return 0; } if (ct_net_wait(t->fd, POLLOUT, -1, 0) == CT_NOT_WANTED) return -2; }
    /* Something may have come right after the last word about keys. */
    if (status == CT_SAID_DONE) return ct_tls_open(t, NULL, 0); if (status != CT_SAID_MORE) return 0;
    for (;;) {
      n = recv(t->fd, b, sizeof b, 0); if (n > 0) break; if (n < 0 && errno == EINTR) continue;
      if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) { if (ct_net_wait(t->fd, POLLIN, -1, 0) == CT_NOT_WANTED) return -2; continue; }
      t->cut = !n; t->broken = true; return 0;
    }
  }
}
/* Reads or writes a piece. Gives how much, 0 at a proper end, -1 for a lost connection, -2 if it is not wanted, -3 if the
   other side is gone without having said that this was all, and -4 if the encryption does not fit. */
static int64_t ct_tls_move(struct ct_tls *t, char *to, const char *from, int64_t len) {
  int64_t taken = 0; if (!to && len > 65536) len = 65536;
  for (;;) {
    if (!ct_wanted()) return -2;
    pthread_mutex_lock(&t->lock); int wait = 0; int64_t give = 0; int lost = 0;
    if (to && t->in_at < t->in_len) { give = t->in_len - t->in_at < len ? t->in_len - t->in_at : len; memcpy(to, t->in + t->in_at, (size_t)give); t->in_at += give; }
    else if (to && t->ended) { pthread_mutex_unlock(&t->lock); return 0; }
    else if (t->broken) give = -3;
    else if (to) {
      char b[16384]; ssize_t n = recv(t->fd, b, sizeof b, 0);
      if (!n) { t->cut = t->broken = true; give = -3; }
      else if (n < 0) { if (errno == EAGAIN || errno == EWOULDBLOCK) wait = POLLIN; else if (errno != EINTR) { lost = errno; t->broken = true; give = -1; } }
      else { if (!ct_tls_open(t, b, n)) give = -4; if (ct_tls_flush(t) < 0) t->broken = true; }
    } else {
      if (!taken) { ct_said s = ct_tls_ask(t, 'w', from, len); if (s.status == CT_SAID_NO) give = -4; else taken = len; free(s.all); }
      if (taken) { int k = ct_tls_flush(t); if (k > 0) give = taken; else if (k < 0) { lost = errno; t->broken = true; give = -1; } else wait = POLLOUT; }
    }
    pthread_mutex_unlock(&t->lock); if (lost) errno = lost; if (give) return give;
    if (wait && ct_net_wait(t->fd, (short)wait, -1, 0) == CT_NOT_WANTED) return -2;
  }
}
/* Whether reading gives something without waiting for the other side: what was opened already, or the end. */
static bool ct_tls_held(struct ct_tls *t) { pthread_mutex_lock(&t->lock); bool b = t->broken || t->ended || t->in_at < t->in_len; pthread_mutex_unlock(&t->lock); return b; }
/* Tells the other side that this was all. */
static void ct_tls_end(struct ct_tls *t, int64_t until) {
  for (bool said = false;; said = true) {
    pthread_mutex_lock(&t->lock); int k = 1; if (!t->broken) { if (!said) { ct_said s = ct_tls_ask(t, 'c', NULL, 0); free(s.all); } k = ct_tls_flush(t); } pthread_mutex_unlock(&t->lock);
    if (k || ct_net_wait(t->fd, POLLOUT, -1, until) != CT_READY) return;
  }
}
static const char *ct_ssl_other(long e) { (void)e; return "this system does not trust its certificate"; }
