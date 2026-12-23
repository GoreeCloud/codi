/* The way in from Kotlin and Java. Their machine passes a table of functions, in an order that the JNI specification fixes
   for good, so no header of theirs is needed. Text crosses as UTF-8 bytes, because JNI's own text is not real UTF-8. */
typedef const void *const *ct_jvm;
static int32_t ct_jni_len(ct_jvm *env, void *a) { return ((int32_t (*)(ct_jvm *, void *))(*env)[171])(env, a); }
static void ct_jni_put(ct_jvm *env, void *list, void *v) { ((void (*)(ct_jvm *, void *, int32_t, void *))(*env)[174])(env, list, 0, v); }
static void *ct_jni_new(ct_jvm *env, int32_t n) { return ((void *(*)(ct_jvm *, int32_t))(*env)[176])(env, n); }
static void ct_jni_get(ct_jvm *env, void *a, int32_t n, void *to) { ((void (*)(ct_jvm *, void *, int32_t, int32_t, void *))(*env)[200])(env, a, 0, n, to); }
static void ct_jni_set(ct_jvm *env, void *a, int32_t at, int32_t n, const void *from) { ((void (*)(ct_jvm *, void *, int32_t, int32_t, const void *))(*env)[208])(env, a, at, n, from); }
/* These copies are made before Codi's lock is held, so they are not Codi's blocks, but they are counted with them. */
#ifdef CT_CHECK_MEMORY
#define CT_JNI_COUNT(n) __atomic_add_fetch(&ct_live, n, __ATOMIC_RELAXED)
#else
#define CT_JNI_COUNT(n) ((void)0)
#endif
/* A length below zero means that there was no memory. */
static codi_text ct_jni_in(ct_jvm *env, void *a) {
  int32_t n = ct_jni_len(env, a); if (!n) return (codi_text){ 0 };
  char *p = malloc((size_t)n); if (!p) return (codi_text){ 0, -1, 0 };
  CT_JNI_COUNT(1); ct_jni_get(env, a, n, p); return (codi_text){ p, n, 0 };
}
__attribute__((unused)) static void ct_jni_drop(codi_text t) { if (t.data) { free((void *)t.data); CT_JNI_COUNT(-1); } }
__attribute__((unused)) static int ct_jni_full(codi_text *error) { *error = ct_text_out(CT_T("out of memory")); return CODI_STOPPED; }
/* The first byte is the code, and the reason follows. Without memory for it, the machine throws an error of its own. */
static void ct_jni_why(ct_jvm *env, void *why, int code, codi_text *error) {
  int32_t n = error->len > 0x3fffffff ? 0x3fffffff : (int32_t)error->len; void *a = ct_jni_new(env, n + 1); signed char b = (signed char)code;
  if (a) { ct_jni_set(env, a, 0, 1, &b); if (n) ct_jni_set(env, a, 1, n, error->data); ct_jni_put(env, why, a); }
  ct_give_back(error);
}
__attribute__((unused)) static void *ct_jni_out(ct_jvm *env, codi_text *t, void *why) {
  void *a = 0;
  if (t->len > 0x7ffffff0) { codi_text e = ct_text_out(CT_T("this text is too long for Kotlin")); ct_jni_why(env, why, CODI_STOPPED, &e); }
  else { a = ct_jni_new(env, (int32_t)t->len); if (a && t->len) ct_jni_set(env, a, 0, (int32_t)t->len, t->data); }
  ct_give_back(t); return a;
}
