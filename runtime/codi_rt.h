/* Codi stage-0 runtime. Values are never freed before exit in this stage. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef uint8_t ct_unit;
typedef struct { const char *p; int64_t len; } ct_text;
#define CT_COLD __attribute__((cold, noinline, noreturn))
#define CT_LIKELY(x) __builtin_expect(!!(x), 1)
#define CT_T(s) ((ct_text){ s, sizeof(s) - 1 })

#ifdef __wasm__
#define IMPORT(n) __attribute__((import_module("codi"), import_name(n)))
IMPORT("write") void ct_host_write(int fd, const char *p, int len);
IMPORT("exit") __attribute__((noreturn)) void ct_host_exit(int code);
IMPORT("clock_ms") double ct_host_clock(void);
IMPORT("ftoa") int ct_host_ftoa(double v, char *out);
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
static void ct_host_write(int fd, const char *p, int64_t len) { fwrite(p, 1, (size_t)len, fd == 2 ? stderr : stdout); }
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
CT_COLD static void ct_trap(const char *what, int line) {
  char b[24]; int n = ct_itoa(line, b);
#ifndef __wasm__
  fflush(stdout);
#endif
  ct_err("codi: stopped at line "); ct_host_write(2, b, n); ct_err(": "); ct_err(what); ct_err("\n");
  ct_host_exit(101);
}
#ifdef __wasm__
static void *ct_alloc(int64_t n) {
  if (n < 0 || n > 0x7fff0000) ct_trap("out of memory", 0);
  if (!ct_top) ct_top = (uintptr_t)&__heap_base;
  uintptr_t p = (ct_top + 15) & ~(uintptr_t)15, end = p + (uintptr_t)n;
  uintptr_t have = __builtin_wasm_memory_size(0) * 65536u;
  if (end > have && __builtin_wasm_memory_grow(0, (end - have + 65535) / 65536) == (size_t)-1) ct_trap("out of memory", 0);
  ct_top = end; return (void *)p;
}
#else
static void *ct_alloc(int64_t n) { void *p = n < 0 ? NULL : malloc(n ? (size_t)n : 1); if (!p) ct_trap("out of memory", 0); return p; }
#endif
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
static ct_text ct_cat(int n, const ct_text *t) {
  int64_t len = 0, k = 0; for (int i = 0; i < n; i++) len += t[i].len;
  char *p = ct_alloc(len); for (int i = 0; i < n; i++) { memcpy(p + k, t[i].p, (size_t)t[i].len); k += t[i].len; }
  return (ct_text){ p, len };
}
static ct_text ct_int_text(int64_t v) { char b[24]; int n = ct_itoa(v, b); char *p = ct_alloc(n); memcpy(p, b, (size_t)n); return (ct_text){ p, n }; }
static ct_text ct_float_text(double v) {
  char b[40]; int n;
#ifdef __wasm__
  n = ct_host_ftoa(v, b);
#else
  if (isnan(v)) { n = 3; memcpy(b, "NaN", 3); } else if (isinf(v)) { n = snprintf(b, sizeof b, v < 0 ? "-Infinity" : "Infinity"); }
  else {
    for (int d = 1; d <= 17; d++) { n = snprintf(b, sizeof b, "%.*g", d, v); if (strtod(b, NULL) == v) break; }
    double a = fabs(v);
    if (strchr(b, 'e') && a >= 1e-6 && a < 1e21) { /* plain notation in the same range as the web target */
      int d = 0; if (a < 1) for (d = 1; d <= 23; d++) { n = snprintf(b, sizeof b, "%.*f", d, v); if (strtod(b, NULL) == v) break; }
      else n = snprintf(b, sizeof b, "%.0f", v);
    }
    if (!strpbrk(b, ".e")) { b[n++] = '.'; b[n++] = '0'; }
  }
#endif
  char *p = ct_alloc(n); memcpy(p, b, (size_t)n); return (ct_text){ p, n };
}
static ct_text ct_bool_text(bool v) { return v ? CT_T("true") : CT_T("false"); }
static ct_unit ct_print(ct_text t) { ct_host_write(1, t.p, t.len); ct_host_write(1, "\n", 1); return 0; }
static ct_text ct_slice(ct_text t, int64_t a, int64_t b, int l) { if (a < 0 || b < a || b > t.len) ct_trap("text slice out of range", l); return (ct_text){ t.p + a, b - a }; }
static int64_t ct_byte(ct_text t, int64_t i, int l) { return (unsigned char)t.p[ct_ix(i, t.len, l)]; }
static ct_text ct_trim(ct_text t) { while (t.len && (unsigned char)t.p[0] <= 32) { t.p++; t.len--; } while (t.len && (unsigned char)t.p[t.len - 1] <= 32) t.len--; return t; }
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
  *out = neg ? v : -v; return (ct_text){ "", 0 };
bad: { ct_text parts[3] = { CT_T("'"), t, CT_T("' is not a whole number") }; return ct_cat(3, parts); }
}
static int64_t ct_f2i(double v, int l) { if (!(v > -9.2233720368547758e18 && v < 9.2233720368547758e18)) ct_trap("Float does not fit in Int", l); return (int64_t)v; }
#ifdef __wasm__
static double ct_sqrt(double v) { return __builtin_sqrt(v); }
static int64_t ct_clock(void) { return (int64_t)ct_host_clock(); }
static ct_text ct_read_file(ct_text path, ct_text *out) { (void)path; (void)out; return CT_T("files are not available on the web target"); }
static ct_text ct_write_file(ct_text path, ct_text data) { (void)path; (void)data; return CT_T("files are not available on the web target"); }
#else
static double ct_sqrt(double v) { return sqrt(v); }
static int64_t ct_clock(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }
static ct_text ct_oserr(ct_text path) { const char *e = strerror(errno); ct_text p[3] = { path, CT_T(": "), { e, (int64_t)strlen(e) } }; return ct_cat(3, p); }
static char *ct_cpath(ct_text t) { char *p = ct_alloc(t.len + 1); memcpy(p, t.p, (size_t)t.len); p[t.len] = 0; return p; }
static ct_text ct_read_file(ct_text path, ct_text *out) {
  FILE *f = fopen(ct_cpath(path), "rb"); if (!f) return ct_oserr(path);
  int64_t cap = 65536, n = 0; char *b = ct_alloc(cap);
  for (;;) { size_t r = fread(b + n, 1, (size_t)(cap - n), f); n += (int64_t)r; if (n < cap) break; char *c = ct_alloc(cap * 2); memcpy(c, b, (size_t)n); free(b); b = c; cap *= 2; }
  if (ferror(f)) { ct_text e = ct_oserr(path); fclose(f); return e; }
  fclose(f); *out = (ct_text){ b, n }; return (ct_text){ "", 0 };
}
static ct_text ct_write_file(ct_text path, ct_text data) {
  FILE *f = fopen(ct_cpath(path), "wb"); if (!f) return ct_oserr(path);
  size_t w = fwrite(data.p, 1, (size_t)data.len, f); int c = fclose(f);
  if ((int64_t)w != data.len || c) return ct_oserr(path); return (ct_text){ "", 0 };
}
#endif
