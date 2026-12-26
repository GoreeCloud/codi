/* Codi runtime. Memory is reference counted: every owned value is released when its last holder goes away.
   Codi values cannot refer back to themselves, so counting never misses a cycle. Counts are not atomic. */
/* Asks the system's header files for everything that they know, such as `accept4`. Clang stops at a function that nobody declared. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef uint8_t ct_unit;
typedef struct { int64_t rc, cap; char d[]; } ct_buf;
/* `o` is the buffer that owns the bytes, or NULL for text built into the program. */
typedef struct { const char *p; int64_t len; ct_buf *o; } ct_text;
#define CT_CLEAN(f) __attribute__((cleanup(f)))
/* Takes a value out of a variable and leaves an empty one that is safe to release. */
#define CT_MOVE(v) ({ __auto_type ct_m = v; v = (__typeof__(v)){ 0 }; ct_m; })
#define CT_COLD __attribute__((cold, noinline, noreturn))
#define CT_LIKELY(x) __builtin_expect(!!(x), 1)
#define CT_T(s) ((ct_text){ s, sizeof(s) - 1, 0 })

#ifdef __wasm__
#define IMPORT(n) __attribute__((import_module("codi"), import_name(n)))
IMPORT("write") void ct_host_write(int fd, const char *p, int len);
IMPORT("exit") __attribute__((noreturn)) void ct_host_exit(int code);
IMPORT("clock_ms") double ct_host_clock(void);
IMPORT("number") double ct_host_number(const char *p, int len);
IMPORT("seed") double ct_host_seed(void);
IMPORT("ftoa") int ct_host_ftoa(double v, char *out);
IMPORT("input_take") int ct_host_input_take(int line);
IMPORT("input_copy") void ct_host_input_copy(char *out);
IMPORT("stop") __attribute__((noreturn)) void ct_host_stop(const char *why, int len);
extern unsigned char __heap_base;
static uintptr_t ct_top;
void *memcpy(void *d, const void *s, size_t n) { __asm__("local.get %0\nlocal.get %1\nlocal.get %2\nmemory.copy 0, 0" :: "r"(d), "r"(s), "r"(n)); return d; }
void *memset(void *d, int c, size_t n) { __asm__("local.get %0\nlocal.get %1\nlocal.get %2\nmemory.fill 0" :: "r"(d), "r"(c), "r"(n)); return d; }
int memcmp(const void *a, const void *b, size_t n) { const unsigned char *x = a, *y = b; for (size_t i = 0; i < n; i++) if (x[i] != y[i]) return x[i] - y[i]; return 0; }
/* 128-bit multiply that clang calls for checked Int multiplication on wasm32. */
__int128 __multi3(__int128 a, __int128 b) {
  uint64_t x = (uint64_t)a, y = (uint64_t)b, xl = x & 0xffffffffu, xh = x >> 32, yl = y & 0xffffffffu, yh = y >> 32;
  uint64_t ll = xl * yl, lh = xl * yh, hl = xh * yl, mid = (ll >> 32) + (lh & 0xffffffffu) + (hl & 0xffffffffu);
  uint64_t hi = xh * yh + (lh >> 32) + (hl >> 32) + (mid >> 32) + (uint64_t)(a >> 64) * y + x * (uint64_t)(b >> 64);
  return (__int128)(((unsigned __int128)hi << 64) | ((mid << 32) | (ll & 0xffffffffu)));
}
#else
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>
static int ct_argc; static char **ct_argv;
#if defined(__ANDROID__) && defined(CT_LIBRARY)
/* An Android app has nowhere to print, so lines go to the system's log under the library's name. Long ones are cut between
   characters, because the log has room for about 4000 bytes in each entry. */
#include <android/log.h>
static void ct_host_write(int fd, const char *p, int64_t len) {
  static char line[2][3001]; static int n[2]; int e = fd == 2;
  for (int64_t i = 0; i <= len; i++) {
    bool end = i < len && p[i] == '\n'; if (i == len && !end) break;
    if (end || (n[e] > 2990 && (p[i] & 0xC0) != 0x80)) { line[e][n[e]] = 0; __android_log_write(e ? ANDROID_LOG_ERROR : ANDROID_LOG_INFO, CT_LIBRARY, line[e]); n[e] = 0; if (end) continue; }
    if (n[e] < 3000) line[e][n[e]++] = p[i] ? p[i] : ' ';
  }
}
#else
static void ct_host_write(int fd, const char *p, int64_t len) { fwrite(p, 1, (size_t)len, fd == 2 ? stderr : stdout); }
#endif
__attribute__((noreturn)) static void ct_host_exit(int code) { fflush(stdout); exit(code); }
#endif

static void ct_err(const char *s) { int n = 0; while (s[n]) n++; ct_host_write(2, s, n); }
static int ct_itoa(int64_t v, char *out) {
  char b[24]; int n = 0, k = 0; uint64_t u = v < 0 ? 0 - (uint64_t)v : (uint64_t)v;
  do { b[n++] = (char)('0' + u % 10); u /= 10; } while (u);
  if (v < 0) out[k++] = '-';
  while (n) out[k++] = b[--n];
  return k;
}
static const char *const ct_files[] = { CT_FILES };
/* Counts, for programs that run several tasks. Threads only exist while tasks run, and `ct_many` changes only when there is
   one, so the slower way of counting is used exactly when it is needed. */
#if defined(CT_TASKS) && !defined(__wasm__)
#include <setjmp.h>
#include <pthread.h>
static int ct_many;
#define CT_LOCAL _Thread_local
#define CT_UP(x) (ct_many ? (void)__atomic_fetch_add(&(x), 1, __ATOMIC_RELAXED) : (void)(x)++)
#define CT_LAST(x) (ct_many ? __atomic_sub_fetch(&(x), 1, __ATOMIC_ACQ_REL) == 0 : --(x) == 0)
#define CT_ONLY(x) (ct_many ? __atomic_load_n(&(x), __ATOMIC_ACQUIRE) == 1 : (x) == 1)
/* Where a task goes on when its code has to stop. */
typedef struct { jmp_buf back; const char *what; int at; } ct_jump;
static CT_LOCAL ct_jump *ct_out;
#define CT_LEAVE_TASK(w, l) do { if (ct_out) { ct_out->what = w; ct_out->at = l; _longjmp(ct_out->back, 1); } } while (0)
static pthread_mutex_t ct_print_lock = PTHREAD_MUTEX_INITIALIZER;
#define CT_PRINTING() pthread_mutex_lock(&ct_print_lock)
#define CT_PRINTED() pthread_mutex_unlock(&ct_print_lock)
#else
#define CT_LOCAL
#define CT_UP(x) ((void)(x)++)
#define CT_LAST(x) (--(x) == 0)
#define CT_ONLY(x) ((x) == 1)
#define CT_LEAVE_TASK(w, l) ((void)0)
#define CT_PRINTING() ((void)0)
#define CT_PRINTED() ((void)0)
#endif
/* `at` holds the file number and the line. */
#ifdef CT_LIBRARY
/* In a library the caller goes on: the reason is kept, and the exported function that was called returns. */
static char ct_why[400]; static int ct_why_len;
static int ct_len(const char *s) { int n = 0; while (s[n]) n++; return n; }
#ifdef __wasm__
/* On the web the host throws an exception, and JavaScript puts the stack back. There are no threads, so no lock. */
#define CT_LOCK() ((void)0)
#define CT_UNLOCK() ((void)0)
#define CT_CAUGHT() 0
#define CT_LEAVE() ct_host_stop(ct_why, ct_why_len)
#else
#include <setjmp.h>
#include <pthread.h>
static pthread_mutex_t ct_lock = PTHREAD_MUTEX_INITIALIZER; static jmp_buf ct_stop;
#define CT_LOCK() pthread_mutex_lock(&ct_lock)
#define CT_UNLOCK() pthread_mutex_unlock(&ct_lock)
#define CT_CAUGHT() _setjmp(ct_stop)
#define CT_LEAVE() _longjmp(ct_stop, 1)
#endif
static void ct_say(const char *s, int n) { while (n-- > 0 && ct_why_len < (int)sizeof ct_why) ct_why[ct_why_len++] = *s++; }
CT_COLD static void ct_trap(const char *what, int at) {
  CT_LEAVE_TASK(what, at); char b[24]; int n = ct_itoa(at & 0xfffff, b); ct_why_len = 0;
  if (at) { const char *f = ct_files[at >> 20]; ct_say("stopped at ", 11); ct_say(f, ct_len(f)); ct_say(", line ", 7); ct_say(b, n); ct_say(": ", 2); }
  ct_say(what, ct_len(what)); CT_LEAVE();
}
#else
CT_COLD static void ct_trap(const char *what, int at) {
  CT_LEAVE_TASK(what, at); char b[24]; int n = ct_itoa(at & 0xfffff, b);
#ifndef __wasm__
  fflush(stdout);
#endif
  ct_err("codi: stopped at "); ct_err(ct_files[at >> 20]); ct_err(", line "); ct_host_write(2, b, n); ct_err(": "); ct_err(what); ct_err("\n");
  ct_host_exit(101);
}
#endif
#ifdef __wasm__
/* Free lists by power of two, on top of a growing heap. Each block keeps its class in 8 bytes before it. */
static void *ct_free_list[32];
static void *ct_raw_alloc(int64_t n) {
  if (n < 0 || n > 0x3ffffff0) return NULL;
  int c = 4; while (((int64_t)1 << c) < n + 8) c++;
  if (ct_free_list[c]) { void *p = ct_free_list[c]; ct_free_list[c] = *(void **)p; return p; }
  if (!ct_top) ct_top = ((uintptr_t)&__heap_base + 7) & ~(uintptr_t)7;
  uintptr_t p = ct_top, size = (uintptr_t)1 << c, have = __builtin_wasm_memory_size(0) * 65536u;
  if (size > UINTPTR_MAX - p) return NULL;
  if (p + size > have && __builtin_wasm_memory_grow(0, (p + size - have + 65535) / 65536) == (size_t)-1) return NULL;
  ct_top = p + size; *(int64_t *)p = c; return (void *)(p + 8);
}
static void ct_raw_free(void *p) { if (!p) return; int c = (int)((int64_t *)p)[-1]; *(void **)p = ct_free_list[c]; ct_free_list[c] = p; }
static void *ct_raw_realloc(void *p, int64_t n) {
  if (!p) return ct_raw_alloc(n);
  int64_t room = ((int64_t)1 << ((int64_t *)p)[-1]) - 8; if (n <= room) return p;
  void *q = ct_raw_alloc(n); if (q) { memcpy(q, p, (size_t)room); ct_raw_free(p); } return q;
}
#else
#ifdef CT_POOLS
/* A program that goes on after a mistake, such as a server, keeps a list of the blocks that each piece of work holds. When a
   piece of work crashes, nobody else knows them any more, and they are given back from this list. */
typedef struct ct_block { struct ct_block *next, **at; struct ct_pool *in; int64_t pad; } ct_block;
/* `shared`: other threads work for it at the moment. `lost`: something inside crashed, and may have kept a count on what is here. */
typedef struct ct_pool { struct ct_pool *up; ct_block *first; int shared, lost; pthread_mutex_t lock; } ct_pool;
static CT_LOCAL ct_pool *ct_pool_now;
static void ct_link(ct_block *b, ct_pool *p) {
  b->in = p; if (!p) return;
  bool lock = __atomic_load_n(&p->shared, __ATOMIC_RELAXED); if (lock) pthread_mutex_lock(&p->lock);
  b->next = p->first; b->at = &p->first; if (b->next) b->next->at = &b->next; p->first = b; if (lock) pthread_mutex_unlock(&p->lock);
}
static void ct_unlink(ct_block *b) {
  ct_pool *p = b->in; if (!p) return;
  bool lock = __atomic_load_n(&p->shared, __ATOMIC_RELAXED); if (lock) pthread_mutex_lock(&p->lock);
  *b->at = b->next; if (b->next) b->next->at = b->at; if (lock) pthread_mutex_unlock(&p->lock);
}
static void *ct_raw_alloc(int64_t n) { ct_block *b = n < 0 || n > INT64_MAX - 64 ? NULL : malloc((size_t)n + sizeof *b); if (!b) return NULL; ct_link(b, ct_pool_now); return b + 1; }
static void ct_raw_free(void *p) { if (!p) return; ct_block *b = (ct_block *)p - 1; ct_unlink(b); free(b); }
static void *ct_raw_realloc(void *p, int64_t n) {
  if (!p) return ct_raw_alloc(n); if (n < 0 || n > INT64_MAX - 64) return NULL;
  ct_block *b = (ct_block *)p - 1, *new; ct_pool *in = b->in; ct_unlink(b); new = realloc(b, (size_t)n + sizeof *b); ct_link(new ? new : b, in); return new ? new + 1 : NULL;
}
#else
static void *ct_raw_alloc(int64_t n) { return n < 0 ? NULL : malloc(n ? (size_t)n : 1); }
static void ct_raw_free(void *p) { free(p); }
static void *ct_raw_realloc(void *p, int64_t n) { return n < 0 ? NULL : realloc(p, (size_t)n); }
#endif
#endif
#ifdef CT_CHECK_MEMORY
/* `--check-memory`: count every block so that a program can prove it released everything. */
static int64_t ct_live, ct_bytes, ct_peak, ct_total;
#ifdef CT_TASKS
#define CT_SUM(x, n) __atomic_add_fetch(&(x), n, __ATOMIC_RELAXED)
#else
#define CT_SUM(x, n) ((x) += (n))
#endif
static void ct_count_in(int64_t n) {
  CT_SUM(ct_live, 1); CT_SUM(ct_total, 1); int64_t b = CT_SUM(ct_bytes, n);
#ifdef CT_TASKS
  int64_t p = __atomic_load_n(&ct_peak, __ATOMIC_RELAXED); while (b > p && !__atomic_compare_exchange_n(&ct_peak, &p, b, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { }
#else
  if (b > ct_peak) ct_peak = b;
#endif
}
#define CT_HEAD 16
static void *ct_alloc(int64_t n) { int64_t *p = ct_raw_alloc(n + 16); if (!p) ct_trap("out of memory", 0); p[0] = n; ct_count_in(n); return p + 2; }
static void ct_free(void *v) { if (!v) return; int64_t *p = (int64_t *)v - 2; CT_SUM(ct_live, -1); CT_SUM(ct_bytes, -p[0]); memset(p, 0xDD, (size_t)p[0] + 16); ct_raw_free(p); }
static void *ct_realloc(void *v, int64_t n) {
  if (!v) return ct_alloc(n);
  int64_t *p = (int64_t *)v - 2, old = p[0]; p = ct_raw_realloc(p, n + 16); if (!p) ct_trap("out of memory", 0);
  p[0] = n; CT_SUM(ct_live, -1); CT_SUM(ct_total, -1); CT_SUM(ct_bytes, -old); ct_count_in(n); return p + 2;
}
static void ct_memory_report(void) {
#ifndef __wasm__
  fflush(stdout);
#endif
  char b[24]; ct_err(ct_live ? "memory: LEAKED " : "memory: all released, "); if (ct_live) { ct_host_write(2, b, ct_itoa(ct_live, b)); ct_err(" blocks, "); }
  ct_host_write(2, b, ct_itoa(ct_total, b)); ct_err(" allocations, peak "); ct_host_write(2, b, ct_itoa(ct_peak, b)); ct_err(" bytes\n");
  if (ct_live) ct_host_exit(99);
}
#else
#define CT_HEAD 0
static void *ct_alloc(int64_t n) { void *p = ct_raw_alloc(n); if (!p) ct_trap("out of memory", 0); return p; }
static void ct_free(void *p) { ct_raw_free(p); }
static void *ct_realloc(void *v, int64_t n) { void *p = ct_raw_realloc(v, n); if (!p) ct_trap("out of memory", 0); return p; }
static void ct_memory_report(void) {}
#endif
/* Releasing a long chain must not use a long stack: past a fixed depth the rest waits in a list. */
typedef void (*ct_kill_fn)(void *p, int64_t len);
typedef struct ct_wait { struct ct_wait *next; ct_kill_fn fn; void *p; int64_t len; } ct_wait;
static CT_LOCAL ct_wait *ct_waiting; static CT_LOCAL int ct_depth;
static void ct_kill(ct_kill_fn fn, void *p, int64_t len) {
  if (ct_depth >= 64) { ct_wait *w = ct_alloc(sizeof *w); *w = (ct_wait){ ct_waiting, fn, p, len }; ct_waiting = w; return; }
  ct_depth++; fn(p, len); ct_depth--;
  if (!ct_depth) while (ct_waiting) { ct_wait w = *ct_waiting; ct_free(ct_waiting); ct_waiting = w.next; ct_depth++; w.fn(w.p, w.len); ct_depth--; }
}
/* What a function value holds on to: its count, how to release it, then the values it uses. */
typedef struct { int64_t rc; ct_kill_fn kill; } ct_env;
/* List storage is preceded by its count, padded to keep 16-byte alignment. */
#define CT_RC(d) (((int64_t *)(d))[-2])
static inline ct_text dup_T(ct_text t) { if (t.o) CT_UP(t.o->rc); return t; }
static inline void drop_T(ct_text *t) { if (t->o && CT_LAST(t->o->rc)) ct_free(t->o); }
static ct_text ct_new_text(int64_t len, int64_t cap) { ct_buf *b = ct_alloc((int64_t)sizeof(ct_buf) + cap); b->rc = 1; b->cap = cap; return (ct_text){ b->d, len, b }; }
static ct_text ct_copy_text(const char *p, int64_t n) { ct_text t = ct_new_text(n, n); memcpy(t.o->d, p, (size_t)n); return t; }
static ct_text *ct_fail(ct_text t) { ct_text *p = ct_alloc(sizeof *p); *p = t; return p; }
static ct_text ct_take_error(ct_text *e) { ct_text t = *e; ct_free(e); return t; }
static inline int64_t ct_add(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_expect(__builtin_add_overflow(a, b, &r), 0)) ct_trap("integer overflow", l); return r; }
static inline int64_t ct_sub(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_expect(__builtin_sub_overflow(a, b, &r), 0)) ct_trap("integer overflow", l); return r; }
static inline int64_t ct_mul(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_expect(__builtin_mul_overflow(a, b, &r), 0)) ct_trap("integer overflow", l); return r; }
static inline int64_t ct_div(int64_t a, int64_t b, int l) { if (!CT_LIKELY(b)) ct_trap("division by zero", l); if (b == -1) return ct_sub(0, a, l); return a / b; }
static inline int64_t ct_mod(int64_t a, int64_t b, int l) { if (!CT_LIKELY(b)) ct_trap("division by zero", l); if (b == -1) return 0; return a % b; }
static inline int64_t ct_shl(int64_t a, int64_t b, int l) { if ((uint64_t)b > 63) ct_trap("shift amount outside 0..63", l); return (int64_t)((uint64_t)a << b); }
static inline int64_t ct_shr(int64_t a, int64_t b, int l) { if ((uint64_t)b > 63) ct_trap("shift amount outside 0..63", l); return a >> b; }
static inline int64_t ct_ix(int64_t i, int64_t n, int l) { if (!CT_LIKELY((uint64_t)i < (uint64_t)n)) ct_trap("index outside the list", l); return i; }
static inline int64_t ct_count(int64_t n, int64_t sz, int l) { int64_t r; if (n < 0 || n > INT64_MAX / 64 / sz) ct_trap("invalid list size", l); r = n * sz; return r; }
static inline bool ct_text_eq(ct_text a, ct_text b) { return a.len == b.len && memcmp(a.p, b.p, (size_t)a.len) == 0; }
static inline int ct_text_cmp(ct_text a, ct_text b) { int64_t n = a.len < b.len ? a.len : b.len; int c = memcmp(a.p, b.p, (size_t)n); return c ? c : (a.len > b.len) - (a.len < b.len); }
/* Keyed hashing for maps. The key is random for each run, so outside data can't be chosen to make keys collide. */
static uint64_t ct_seed;
static uint64_t ct_fold(uint64_t a, uint64_t b) { unsigned __int128 r = (unsigned __int128)a * b; return (uint64_t)r ^ (uint64_t)(r >> 64); }
static __attribute__((noinline)) void ct_make_seed(void) {
#ifdef __wasm__
  ct_seed = (uint64_t)ct_host_seed();
#else
#ifdef __ANDROID__
  arc4random_buf(&ct_seed, sizeof ct_seed); /* getentropy needs Android 9 */
#else
  if (getentropy(&ct_seed, sizeof ct_seed)) ct_seed = (uint64_t)time(NULL) ^ (uint64_t)(uintptr_t)&ct_seed;
#endif
#endif
  ct_seed = ct_fold(ct_seed ^ 0xa0761d6478bd642fULL, 0xe7037ed1a0b428dbULL) | 1;
}
static inline uint64_t ct_key(void) { if (__builtin_expect(!ct_seed, 0)) ct_make_seed(); return ct_seed; }
static inline int64_t ct_hash_mix(int64_t h, int64_t x) { return (int64_t)ct_fold((uint64_t)h ^ ct_key(), (uint64_t)x ^ 0x8ebc6af09c88c6e3ULL); }
/* The key is read once, on its own line: C may work out arguments in any order, so reading `ct_seed` beside a call that
   sets it can still see the old value. */
static inline int64_t ct_hash_int(int64_t v) { uint64_t k = ct_key(); return (int64_t)ct_fold((uint64_t)v ^ k, 0x9e3779b97f4a7c15ULL ^ (k >> 7)); }
static int64_t ct_hash_text(ct_text t) {
  uint64_t k = ct_key(), h = k ^ (uint64_t)t.len; const char *p = t.p; int64_t n = t.len; uint64_t w;
  for (; n >= 8; n -= 8, p += 8) { memcpy(&w, p, 8); h = ct_fold(h ^ w, 0xe7037ed1a0b428dbULL); }
  if (n) { w = 0; memcpy(&w, p, (size_t)n); h = ct_fold(h ^ w, 0x8ebc6af09c88c6e3ULL ^ (uint64_t)n); }
  return (int64_t)ct_fold(h, k ^ 0x9e3779b97f4a7c15ULL);
}
static ct_text ct_cat(int n, const ct_text *t) {
  int64_t len = 0, k = 0; for (int i = 0; i < n; i++) len += t[i].len;
  ct_text r = ct_new_text(len, len); for (int i = 0; i < n; i++) { memcpy(r.o->d + k, t[i].p, (size_t)t[i].len); k += t[i].len; }
  return r;
}
/* `a += b`. Grows in place when nothing else holds the buffer, so building text in a loop stays fast. */
static void ct_append(ct_text *a, ct_text b) {
  int64_t len = a->len + b.len;
  if (a->o && CT_ONLY(a->o->rc) && (a->p - a->o->d) + len <= a->o->cap) { memcpy(a->o->d + (a->p - a->o->d) + a->len, b.p, (size_t)b.len); a->len = len; return; }
  ct_text r = ct_new_text(len, len < 16 ? 32 : len * 2);
  memcpy(r.o->d, a->p, (size_t)a->len); memcpy(r.o->d + a->len, b.p, (size_t)b.len); drop_T(a); *a = r;
}
static ct_text ct_int_text(int64_t v) { char b[24]; return ct_copy_text(b, ct_itoa(v, b)); }
/* A program that uses a Codi library may have chosen a language, and then C writes and reads 1,5 instead of 1.5. So a
   library switches this thread to plain numbers and back. Codi's own programs never choose a language. */
#if defined(CT_LIBRARY) && !defined(__wasm__)
#include <locale.h>
#ifdef __APPLE__
#include <xlocale.h>
#endif
static locale_t ct_plain(void) {
  static locale_t made; locale_t c = __atomic_load_n(&made, __ATOMIC_ACQUIRE), none = (locale_t)0;
  if (!c) { /* Two tasks may get here at once: the first one's is kept. */
    c = newlocale(LC_ALL_MASK, "C", (locale_t)0); if (!c) return uselocale((locale_t)0);
    if (!__atomic_compare_exchange_n(&made, &none, c, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) { freelocale(c); c = none; }
  }
  return uselocale(c);
}
#define CT_PLAIN() locale_t ct_was = ct_plain()
#define CT_PLAIN_END() ((void)uselocale(ct_was))
#else
#define CT_PLAIN() ((void)0)
#define CT_PLAIN_END() ((void)0)
#endif
#ifndef __wasm__
/* The shortest digits that read back as the same number, laid out as JavaScript does, so that native and web programs
   print the same. With 15 digits or fewer the nearest decimal is the right one; the web target leaves this to its host. */
static int ct_float_digits(double v, char *out) {
  if (isnan(v)) { memcpy(out, "NaN", 3); return 3; }
  char *o = out; if (signbit(v)) { *o++ = '-'; v = -v; }
  if (isinf(v)) { memcpy(o, "Infinity", 8); return (int)(o + 8 - out); }
  char b[40]; int e = 0, n = 0, x;
  if (v != 0) {
    CT_PLAIN();
    for (int d = v < 2.2250738585072014e-308 ? 1 : 15;; d++) {
      snprintf(b, sizeof b, "%.*e", d - 1, v); if (d >= 17 || strtod(b, NULL) == v) break;
      /* Above a power of two the numbers lie further apart, so the next decimal up may fit where the nearest does not. */
      if (d == 16 && frexp(v, &x) == 0.5) { int k = 16; while (k > 1 && b[k] == '9') b[k--] = '0'; if (k > 1) { b[k]++; if (strtod(b, NULL) == v) break; } }
    }
    CT_PLAIN_END();
    char *p = b; for (; *p != 'e'; p++) if (*p != '.') b[n++] = *p;
    bool minus = p[1] == '-'; for (p += 2; *p; p++) e = e * 10 + (*p - '0'); if (minus) e = -e;
    while (n > 1 && b[n - 1] == '0') n--;
  } else { b[0] = '0'; n = 1; }
  if (e >= 21 || e < -6) {
    *o++ = b[0]; if (n > 1) { *o++ = '.'; memcpy(o, b + 1, (size_t)n - 1); o += n - 1; }
    *o++ = 'e'; *o++ = e < 0 ? '-' : '+'; return (int)(o + ct_itoa(e < 0 ? -e : e, o) - out);
  }
  if (e < 0) { *o++ = '0'; *o++ = '.'; for (int k = -1; k > e; k--) *o++ = '0'; memcpy(o, b, (size_t)n); return (int)(o + n - out); }
  for (int k = 0; k <= e || k < n; k++) { if (k == e + 1) *o++ = '.'; *o++ = k < n ? b[k] : '0'; }
  if (n <= e + 1) { *o++ = '.'; *o++ = '0'; }
  return (int)(o - out);
}
#endif
static ct_text ct_float_text(double v) {
  char b[48];
#ifdef __wasm__
  int n = ct_host_ftoa(v, b);
#else
  int n = ct_float_digits(v, b);
#endif
  return ct_copy_text(b, n);
}
static ct_text ct_bool_text(bool v) { return v ? CT_T("true") : CT_T("false"); }
static ct_unit ct_print_error(ct_text t) {
#ifndef __wasm__
  fflush(stdout);
#endif
  CT_PRINTING(); ct_host_write(2, t.p, t.len); ct_host_write(2, "\n", 1); CT_PRINTED(); return 0;
}
static ct_unit ct_print(ct_text t) { CT_PRINTING(); ct_host_write(1, t.p, t.len); ct_host_write(1, "\n", 1); CT_PRINTED(); return 0; }
static ct_text ct_slice(ct_text t, int64_t a, int64_t b, int l) { if (a < 0 || b < a || b > t.len) ct_trap("text slice out of range", l); return dup_T((ct_text){ t.p + a, b - a, t.o }); }
static int64_t ct_byte(ct_text t, int64_t i, int l) { return (unsigned char)t.p[ct_ix(i, t.len, l)]; }
static ct_text ct_trim(ct_text t) { while (t.len && (unsigned char)t.p[0] <= 32) { t.p++; t.len--; } while (t.len && (unsigned char)t.p[t.len - 1] <= 32) t.len--; return dup_T(t); }
static int64_t ct_find(ct_text t, ct_text s) { for (int64_t i = 0; i + s.len <= t.len; i++) if (memcmp(t.p + i, s.p, (size_t)s.len) == 0) return i; return -1; }
/* returns an error message, or an empty text on success */
static ct_text ct_parse_int(ct_text t, int64_t *out) {
  int64_t i = 0, v = 0; bool neg = false;
  if (t.len && (t.p[0] == '-' || t.p[0] == '+')) { neg = t.p[0] == '-'; i = 1; }
  if (i == t.len) goto bad;
  for (; i < t.len; i++) {
    int d = t.p[i] - '0'; if (d < 0 || d > 9) goto bad;
    if (v < (INT64_MIN + d) / 10) return CT_T("number is too large for Int");
    v = v * 10 - d;
  }
  if (!neg && v == INT64_MIN) return CT_T("number is too large for Int");
  *out = neg ? v : -v; return CT_T("");
bad: { ct_text parts[3] = { CT_T("'"), t, CT_T("' is not a whole number") }; return ct_cat(3, parts); }
}
/* Digits with an optional sign, point and exponent, and nothing else: not `NaN`, `inf`, `0x1p3` or spaces, which the
   functions below would take. Gives an error message, or an empty text on success. */
static ct_text ct_parse_float(ct_text t, double *out) {
  int64_t i = 0, digits = 0;
  if (t.len && (t.p[0] == '-' || t.p[0] == '+')) i = 1;
  while (i < t.len && t.p[i] >= '0' && t.p[i] <= '9') { i++; digits++; }
  if (i < t.len && t.p[i] == '.') { i++; while (i < t.len && t.p[i] >= '0' && t.p[i] <= '9') { i++; digits++; } }
  if (!digits) goto bad;
  if (i < t.len && (t.p[i] == 'e' || t.p[i] == 'E')) {
    i++; if (i < t.len && (t.p[i] == '-' || t.p[i] == '+')) i++;
    int64_t first = i; while (i < t.len && t.p[i] >= '0' && t.p[i] <= '9') i++;
    if (i == first) goto bad;
  }
  if (i < t.len) goto bad;
#ifdef __wasm__
  double v = ct_host_number(t.p, (int)t.len);
#else
  char *n = ct_alloc(t.len + 1); memcpy(n, t.p, (size_t)t.len); n[t.len] = 0;
  CT_PLAIN(); double v = strtod(n, NULL); CT_PLAIN_END(); ct_free(n);
#endif
  if (v - v != 0) return CT_T("number is too large for Float");
  *out = v; return CT_T("");
bad: { ct_text parts[3] = { CT_T("'"), t, CT_T("' is not a number") }; return ct_cat(3, parts); }
}
static int64_t ct_f2i(double v, int l) { if (!(v >= -9223372036854775808.0 && v < 9223372036854775808.0)) ct_trap("Float does not fit in Int", l); return (int64_t)v; }
#ifdef __wasm__
static double ct_sqrt(double v) { return __builtin_sqrt(v); }
static int64_t ct_clock(void) { return (int64_t)ct_host_clock(); }
static ct_text ct_read_file(ct_text path, ct_text *out) { (void)path; (void)out; return CT_T("files are not available on the web target"); }
static ct_text ct_write_file(ct_text path, ct_text data) { (void)path; (void)data; return CT_T("files are not available on the web target"); }
#else
static double ct_sqrt(double v) { return sqrt(v); }
static int64_t ct_clock(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }
/* A file is not touched any more for a task that has been cancelled. */
#ifdef CT_TASKS
static bool ct_wanted(void);
#define CT_GOES_ON() ct_wanted()
#define CT_CANCEL() do { if (!ct_wanted()) return CT_T("stopped, because the result is no longer needed"); } while (0)
#else
#define CT_GOES_ON() true
#define CT_CANCEL() ((void)0)
#endif
static ct_text ct_oserr(ct_text path) { const char *e = strerror(errno); ct_text p[3] = { path, CT_T(": "), { e, (int64_t)strlen(e), 0 } }; return ct_cat(3, p); }
/* The path as C wants it. It ends at the first zero byte there, so one with such a byte in the middle would lead to another file than
   the one that was looked at. No file can have that name, and none has the empty one that it becomes. */
static char *ct_cpath(ct_text t) { if (t.len && memchr(t.p, 0, (size_t)t.len)) t.len = 0; char *p = ct_alloc(t.len + 1); memcpy(p, t.p, (size_t)t.len); p[t.len] = 0; return p; }
static ct_text ct_read_file(ct_text path, ct_text *out) {
  CT_CANCEL(); char *name = ct_cpath(path); FILE *f = fopen(name, "rb"); ct_free(name); if (!f) return ct_oserr(path);
  int64_t cap = 65536, n = 0; ct_buf *b = ct_alloc((int64_t)sizeof *b + cap);
  for (;;) { size_t r = fread(b->d + n, 1, (size_t)(cap - n), f); n += (int64_t)r; if (n < cap) break; cap *= 2; b = ct_realloc(b, (int64_t)sizeof *b + cap); }
  if (ferror(f)) { ct_text e = ct_oserr(path); fclose(f); ct_free(b); return e; }
  fclose(f); b->rc = 1; b->cap = cap; *out = (ct_text){ b->d, n, b }; return CT_T("");
}
static ct_text ct_write_file(ct_text path, ct_text data) {
  CT_CANCEL(); char *name = ct_cpath(path); FILE *f = fopen(name, "wb"); ct_free(name); if (!f) return ct_oserr(path);
  size_t w = fwrite(data.p, 1, (size_t)data.len, f); int c = fclose(f);
  if ((int64_t)w != data.len || c) return ct_oserr(path); return CT_T("");
}
#endif
