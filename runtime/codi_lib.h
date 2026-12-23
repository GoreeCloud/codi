/* What a library needs on top of the runtime. Calls take turns, because counts are not atomic. When Codi code has to
   stop, the call ends with CODI_STOPPED and the program that made it goes on. */
typedef struct { const char *data; int64_t len; void *owner; } codi_text;
enum { CODI_OK = 0, CODI_ERROR = 1, CODI_STOPPED = 2 };
#define CT_EXPORT __attribute__((visibility("default")))
static ct_text ct_text_in(codi_text t) { if (t.len < 0 || (t.len && !t.data)) ct_trap("text from outside has no data or a negative length", 0); return t.len ? ct_copy_text(t.data, t.len) : CT_T(""); }
static codi_text ct_text_out(ct_text t) { return (codi_text){ t.p, t.len, t.o }; }
static void ct_give_back(codi_text *t) {
  pthread_mutex_lock(&ct_lock); ct_text x = { t->data, t->len, t->owner }; drop_T(&x); *t = (codi_text){ 0 }; pthread_mutex_unlock(&ct_lock);
}
static int ct_failed(ct_text *e, codi_text *error) { ct_text t = ct_take_error(e); if (error) *error = ct_text_out(t); else drop_T(&t); return CODI_ERROR; }
/* Runs after a stop, so it must not stop again: without memory for the reason, the reason is that there is no memory. */
static int ct_stopped(codi_text *error) {
  ct_depth = 0;
  if (error) {
    if (!_setjmp(ct_stop)) *error = ct_text_out(ct_copy_text(ct_why, ct_why_len));
    else *error = ct_text_out(CT_T("out of memory"));
  }
  pthread_mutex_unlock(&ct_lock); return CODI_STOPPED;
}
