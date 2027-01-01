/* System functions behind the standard modules. Each part is included only in programs that use it. */
#ifndef __wasm__
#include <sys/stat.h>
#include <fcntl.h>
#include <dirent.h>
static ct_text *ct_os_fail(ct_text path) { return ct_fail(ct_oserr(path)); }
#endif
#ifdef CT_USE_rt_args
static ty_LT rt_args(void) {
  ty_LT r = { 0 };
#ifndef __wasm__
  for (int i = 1; i < ct_argc; i++) push_LT(&r, ct_copy_text(ct_argv[i], (int64_t)strlen(ct_argv[i])));
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_env
static ty_LT rt_env(ct_text name) {
  ty_LT r = { 0 };
#ifdef __wasm__
  (void)name;
#else
  char *n = ct_cpath(name), *v = getenv(n); ct_free(n); if (v) push_LT(&r, ct_copy_text(v, (int64_t)strlen(v)));
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_read_line
static ty_LT rt_read_line(void) {
  ty_LT r = { 0 };
#ifdef __wasm__
  int n = ct_host_input_take(1); if (n >= 0) { ct_text t = ct_new_text(n, n); ct_host_input_copy(t.o->d); push_LT(&r, t); }
#else
  fflush(stdout); ct_text t = ct_new_text(0, 64); int c; bool any = false;
  while ((c = getc(stdin)) != EOF) { any = true; if (c == '\n') break; char b = (char)c; ct_append(&t, (ct_text){ &b, 1, 0 }); }
  if (any) push_LT(&r, t); else drop_T(&t);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_read_input
static ty_FT rt_read_input(void) {
  ty_FT r = { 0 };
#ifdef __wasm__
  int n = ct_host_input_take(0);
  if (n < 0) r.e = ct_fail(CT_T("this page gave the program no typed input")); else { r.v = ct_new_text(n, n); ct_host_input_copy(r.v.o->d); }
#else
  fflush(stdout); r.v = ct_new_text(0, 4096); char b[4096]; size_t n;
  while ((n = fread(b, 1, sizeof b, stdin)) > 0) ct_append(&r.v, (ct_text){ b, (int64_t)n, 0 });
  if (ferror(stdin)) { drop_T(&r.v); r = (ty_FT){ .e = ct_os_fail(CT_T("input")) }; }
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_info
/* kind, size, mode, device, id, modified and changed (nanoseconds) */
static ty_FLI rt_info(ct_text path, bool follow) {
  ty_FLI r = { 0 };
#ifdef __wasm__
  (void)path; (void)follow; r.e = ct_fail(CT_T("files are not available on the web target"));
#else
  struct stat s; char *n = ct_cpath(path); int bad = follow ? stat(n, &s) : lstat(n, &s); ct_free(n);
  if (bad) { r.e = ct_os_fail(path); return r; }
  int64_t v[7] = { S_ISREG(s.st_mode) ? 0 : S_ISDIR(s.st_mode) ? 1 : S_ISLNK(s.st_mode) ? 2 : 3, s.st_size, s.st_mode & 07777, (int64_t)s.st_dev, (int64_t)s.st_ino,
#ifdef __APPLE__
    s.st_mtimespec.tv_sec * 1000000000LL + s.st_mtimespec.tv_nsec, s.st_ctimespec.tv_sec * 1000000000LL + s.st_ctimespec.tv_nsec };
#else
    s.st_mtim.tv_sec * 1000000000LL + s.st_mtim.tv_nsec, s.st_ctim.tv_sec * 1000000000LL + s.st_ctim.tv_nsec };
#endif
  for (int i = 0; i < 7; i++) push_LI(&r.v, v[i]);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_list
static ty_FLT rt_list(ct_text path) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)path; r.e = ct_fail(CT_T("files are not available on the web target"));
#else
  if (!CT_GOES_ON()) { r.e = ct_fail(CT_T("stopped, because the result is no longer needed")); return r; }
  char *n = ct_cpath(path); DIR *d = opendir(n); ct_free(n); if (!d) { r.e = ct_os_fail(path); return r; }
  struct dirent *e;
  while (errno = 0, (e = readdir(d))) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) push_LT(&r.v, ct_copy_text(e->d_name, (int64_t)strlen(e->d_name)));
  int code = errno; closedir(d); if (code) { errno = code; drop_LT(&r.v); r = (ty_FLT){ .e = ct_os_fail(path) }; }
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_sha256
#ifndef __wasm__
#include "Hacl_Hash_SHA2.h"
static bool ct_same_file(const struct stat *a, const struct stat *b) {
#ifdef __APPLE__
#define CT_NS(s, w) ((s)->st_##w##timespec.tv_sec * 1000000000LL + (s)->st_##w##timespec.tv_nsec)
#else
#define CT_NS(s, w) ((s)->st_##w##tim.tv_sec * 1000000000LL + (s)->st_##w##tim.tv_nsec)
#endif
  return a->st_dev == b->st_dev && a->st_ino == b->st_ino && a->st_mode == b->st_mode && a->st_size == b->st_size && CT_NS(a, m) == CT_NS(b, m) && CT_NS(a, c) == CT_NS(b, c);
}
#endif
/* Hash and size of a regular file. Refuses links, and files that change while being read. */
static ty_FLT rt_sha256(ct_text path, int64_t limit) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)path; (void)limit; r.e = ct_fail(CT_T("files are not available on the web target"));
#else
#define CT_STOP(m) do { ct_text parts[2] = { path, CT_T(m) }; r.e = ct_fail(ct_cat(2, parts)); goto done; } while (0)
  struct stat s, now; char *n = ct_cpath(path); int fd = -1; Hacl_Streaming_MD_state_32 *h = NULL; unsigned char *buf = NULL;
  if (lstat(n, &s)) { r.e = ct_os_fail(path); goto done; }
  if (!S_ISREG(s.st_mode)) CT_STOP(": expected a regular file, not a link or special file");
  if (s.st_size > limit) CT_STOP(": the file is larger than the limit");
  fd = open(n, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
  if (fd < 0) { r.e = ct_os_fail(path); goto done; }
  if (fstat(fd, &now)) { r.e = ct_os_fail(path); goto done; }
  if (!ct_same_file(&s, &now)) CT_STOP(": the file changed before it was read");
  h = Hacl_Hash_SHA2_malloc_256(); buf = ct_alloc(65536); if (!h) ct_trap("out of memory", 0);
  int64_t total = 0; ssize_t k;
  while ((k = read(fd, buf, 65536)) != 0) {
    if (!CT_GOES_ON()) { r.e = ct_fail(CT_T("stopped, because the result is no longer needed")); goto done; }
    if (k < 0) { if (errno == EINTR) continue; r.e = ct_os_fail(path); goto done; }
    total += k; if (total > limit) CT_STOP(": the file is larger than the limit");
    Hacl_Hash_SHA2_update_256(h, buf, (uint32_t)k);
  }
  if (fstat(fd, &now)) { r.e = ct_os_fail(path); goto done; }
  bool same = total == s.st_size && ct_same_file(&s, &now); if (lstat(n, &now)) { r.e = ct_os_fail(path); goto done; }
  if (!same || !ct_same_file(&s, &now)) CT_STOP(": the file changed while it was read");
  unsigned char out[32]; char hex[64]; Hacl_Hash_SHA2_digest_256(h, out);
  for (int i = 0; i < 32; i++) { hex[2 * i] = "0123456789abcdef"[out[i] >> 4]; hex[2 * i + 1] = "0123456789abcdef"[out[i] & 15]; }
  push_LT(&r.v, ct_copy_text(hex, 64)); push_LT(&r.v, ct_int_text(total));
done:
  if (h) Hacl_Hash_SHA2_free_256(h);
  ct_free(buf); if (fd >= 0) close(fd); ct_free(n);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_bytes
static ct_text rt_bytes(ty_LI l) {
  ct_text t = ct_new_text(l.len, l.len);
  for (int64_t i = 0; i < l.len; i++) { if (l.d[i] < 0 || l.d[i] > 255) ct_trap("a byte must be between 0 and 255", 0); t.o->d[i] = (char)l.d[i]; }
  return t;
}
#endif
#ifdef CT_USE_rt_unhex
/* The bytes that small hexadecimal digits stand for, from a position on. Nothing if anything else is among them. */
static ty_LT rt_unhex(ct_text t, int64_t from) {
  /* One more than each digit is worth, so 0 means that it is none. */
  static const unsigned char worth[256] = { ['0'] = 1, ['1'] = 2, ['2'] = 3, ['3'] = 4, ['4'] = 5, ['5'] = 6, ['6'] = 7, ['7'] = 8, ['8'] = 9, ['9'] = 10, ['a'] = 11, ['b'] = 12, ['c'] = 13, ['d'] = 14, ['e'] = 15, ['f'] = 16 };
  ty_LT r = { 0 }; if (from < 0 || from > t.len || (t.len - from) % 2) return r;
  int64_t n = (t.len - from) / 2; ct_text b = ct_new_text(n, n); const unsigned char *p = (const unsigned char *)t.p + from; bool good = true;
  for (int64_t i = 0; i < n; i++) { unsigned h = worth[p[2 * i]], l = worth[p[2 * i + 1]]; good &= h && l; b.o->d[i] = (char)((h - 1) << 4 | (l - 1)); }
  if (good) push_LT(&r, b); else drop_T(&b);
  return r;
}
#endif
#ifdef CT_USE_rt_char
/* The character at a byte position, as code * 8 + length. A byte that is not valid UTF-8 gives 0xDC00 + byte, length 1. */
static int64_t rt_char(ct_text t, int64_t i) {
  if (i < 0 || i >= t.len) ct_trap("text position out of range", 0);
  const unsigned char *p = (const unsigned char *)t.p + i; int64_t left = t.len - i; uint32_t c = p[0]; int n = c < 0x80 ? 1 : c >= 0xC2 && c < 0xE0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : c >= 0xF0 && c < 0xF5 ? 4 : 0;
  if (n == 1) return (int64_t)c * 8 + 1;
  if (n && n <= left) {
    uint32_t v = c & (0x7Fu >> n); bool ok = true;
    for (int k = 1; k < n; k++) { if ((p[k] & 0xC0) != 0x80) ok = false; v = v << 6 | (p[k] & 0x3F); }
    if (ok && !(n == 3 && (v < 0x800 || (v >= 0xD800 && v < 0xE000))) && !(n == 4 && (v < 0x10000 || v > 0x10FFFF))) return (int64_t)v * 8 + n;
  }
  return (int64_t)(0xDC00 + c) * 8 + 1;
}
#endif
#ifdef CT_USE_rt_pack
/* A whole number as this many bytes, the largest part first, as most protocols write it. */
static ct_text rt_pack(int64_t n, int64_t bytes) { char b[8]; for (int64_t i = bytes; i-- > 0; n >>= 8) b[i & 7] = (char)(n & 255); return ct_copy_text(b, bytes & 7); }
#endif
#ifdef CT_USE_rt_unix
/* Seconds since 1970. */
static int64_t rt_unix(void) {
#ifdef __wasm__
  return 0;
#else
  return (int64_t)time(NULL);
#endif
}
#endif
#ifdef CT_USE_rt_sleep
static ty_FN rt_sleep(int64_t ms) {
  int64_t now = ct_clock(), end = ms <= 0 ? now : ms > INT64_MAX - now ? INT64_MAX : now + ms; bool wanted;
#ifdef __wasm__
  /* A page can't wait without holding everything up, so this does just that. */
  while ((wanted = ct_wanted()) && ct_clock() < end) { }
#else
  fflush(stdout); pthread_once(&ct_bell_once, ct_bell_make); pthread_mutex_lock(&ct_bell_lock);
  while ((wanted = ct_wanted()) && (now = ct_clock()) < end) {
    int64_t next = end; for (ct_group *g = ct_in; g; g = g->up) if (g->until && g->until < next) next = g->until;
    if (next > now + 3600000) next = now + 3600000;
#ifdef __APPLE__
    struct timespec t = { (next - now) / 1000, (next - now) % 1000 * 1000000 }; pthread_cond_timedwait_relative_np(&ct_bell, &ct_bell_lock, &t);
#else
    struct timespec t = { next / 1000, next % 1000 * 1000000 }; pthread_cond_timedwait(&ct_bell, &ct_bell_lock, &t);
#endif
  }
  pthread_mutex_unlock(&ct_bell_lock);
#endif
  ty_FN r = { 0 }; if (!wanted) r.e = ct_fail(CT_UNWANTED); return r;
}
#endif
#ifdef CT_USE_rt_time
/* Nanoseconds since 1970. */
static int64_t rt_time(void) {
#ifdef __wasm__
  return 0;
#else
  struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
#endif
}
#endif
#ifdef CT_USE_rt_digest
#ifndef __wasm__
#include "Hacl_Hash_SHA2.h"
#endif
static ct_text rt_digest(ct_text t) {
#ifdef __wasm__
  (void)t; ct_trap("hashing is not available on the web target", 0); return CT_T("");
#else
  Hacl_Streaming_MD_state_32 *h = Hacl_Hash_SHA2_malloc_256(); if (!h) ct_trap("out of memory", 0);
  for (int64_t at = 0; at < t.len;) { int64_t n = t.len - at < 1 << 30 ? t.len - at : 1 << 30; Hacl_Hash_SHA2_update_256(h, (uint8_t *)t.p + at, (uint32_t)n); at += n; }
  unsigned char out[32]; char hex[64]; Hacl_Hash_SHA2_digest_256(h, out); Hacl_Hash_SHA2_free_256(h);
  for (int i = 0; i < 32; i++) { hex[2 * i] = "0123456789abcdef"[out[i] >> 4]; hex[2 * i + 1] = "0123456789abcdef"[out[i] & 15]; }
  return ct_copy_text(hex, 64);
#endif
}
#endif
#ifdef __wasm__
#define CT_NO_FILES(type, name, ...) static type name(__VA_ARGS__) { type r = { 0 }; r.e = ct_fail(CT_T("files are not available on the web target")); return r; }
#endif
#ifdef CT_USE_rt_there
#ifdef __wasm__
CT_NO_FILES(ty_FB, rt_there, ct_text path)
#else
static ty_FB rt_there(ct_text path) {
  ty_FB r = { 0 }; struct stat s; char *n = ct_cpath(path); int bad = lstat(n, &s); ct_free(n);
  if (!bad) r.v = true; else if (errno != ENOENT && errno != ENOTDIR) r.e = ct_os_fail(path); return r;
}
#endif
#endif
#ifdef CT_USE_rt_load
/* What is in a regular file, and then what `rt_info` says about that same file. */
#ifdef __wasm__
CT_NO_FILES(ty_FLT, rt_load, ct_text path, bool follow, int64_t limit)
#else
static ty_FLT rt_load(ct_text path, bool follow, int64_t limit) {
  ty_FLT r = { 0 }; struct stat s; if (!CT_GOES_ON()) { r.e = ct_fail(CT_T("stopped, because the result is no longer needed")); return r; }
  char *n = ct_cpath(path); int fd = open(n, O_RDONLY | O_NONBLOCK | O_CLOEXEC | (follow ? 0 : O_NOFOLLOW)); ct_free(n);
#define CT_NO_LOAD(m) do { ct_text parts[2] = { path, CT_T(m) }; r.e = ct_fail(ct_cat(2, parts)); close(fd); return r; } while (0)
  if (fd < 0) { if (errno == ELOOP && !follow) { ct_text parts[2] = { path, CT_T(": expected a regular file, not a link or special file") }; r.e = ct_fail(ct_cat(2, parts)); } else r.e = ct_os_fail(path); return r; }
  if (fstat(fd, &s)) { r.e = ct_os_fail(path); close(fd); return r; }
  if (!S_ISREG(s.st_mode)) CT_NO_LOAD(": expected a regular file, not a link or special file");
  if (limit < 0 || s.st_size > limit) CT_NO_LOAD(": the file is larger than the limit");
  ct_text t = ct_new_text(0, s.st_size + 1); char b[16384]; ssize_t k;
  while ((k = read(fd, b, sizeof b)) != 0) {
    if (k < 0) { if (errno == EINTR) continue; r.e = ct_os_fail(path); drop_T(&t); close(fd); return r; }
    ct_append(&t, (ct_text){ b, k, 0 }); if (t.len > limit) { drop_T(&t); CT_NO_LOAD(": the file is larger than the limit"); }
  }
  close(fd); push_LT(&r.v, t);
  int64_t v[7] = { 0, t.len, s.st_mode & 07777, (int64_t)s.st_dev, (int64_t)s.st_ino,
#ifdef __APPLE__
    s.st_mtimespec.tv_sec * 1000000000LL + s.st_mtimespec.tv_nsec, s.st_ctimespec.tv_sec * 1000000000LL + s.st_ctimespec.tv_nsec };
#else
    s.st_mtim.tv_sec * 1000000000LL + s.st_mtim.tv_nsec, s.st_ctim.tv_sec * 1000000000LL + s.st_ctim.tv_nsec };
#endif
  for (int i = 0; i < 7; i++) push_LT(&r.v, ct_int_text(v[i]));
  return r;
}
#endif
#endif
#if (defined(CT_USE_rt_replace) || defined(CT_USE_rt_remove) || defined(CT_USE_rt_folder)) && !defined(__wasm__)
/* Makes a new, moved or removed name in this folder survive a power cut. `path` is what is in the folder. */
static bool ct_sync_folder(ct_text path) {
  int64_t n = path.len; while (n > 1 && path.p[n - 1] == '/') n--;
  while (n && path.p[n - 1] != '/') n--;
  char *d = ct_cpath(n ? (ct_text){ path.p, n, 0 } : CT_T(".")); int fd = open(d, O_RDONLY | O_DIRECTORY | O_CLOEXEC); ct_free(d); if (fd < 0) return false;
  /* Some file systems can't do this for a folder, and say EINVAL. */
  bool ok = !fsync(fd) || errno == EINVAL; int e = errno; close(fd); errno = e; return ok;
}
#endif
#ifdef CT_USE_rt_replace
#ifdef __wasm__
CT_NO_FILES(ty_FN, rt_replace, ct_text path, ct_text data)
#else
static ty_FN rt_replace(ct_text path, ct_text data) {
  static int64_t count; ty_FN r = { 0 }; if (!CT_GOES_ON()) { r.e = ct_fail(CT_T("stopped, because the result is no longer needed")); return r; }
  int64_t at = path.len; while (at && path.p[at - 1] != '/') at--;
  char *to = ct_cpath(path), *from = NULL; int fd = -1;
  for (int i = 0; i < 100 && fd < 0; i++) {
    struct timespec now; clock_gettime(CLOCK_REALTIME, &now); char name[80]; int k = snprintf(name, sizeof name, ".new-%lx-%lx-%llx", (long)getpid(), (long)now.tv_nsec, (long long)__atomic_add_fetch(&count, 1, __ATOMIC_RELAXED));
    ct_text parts[2] = { { path.p, at, 0 }, { name, k, 0 } }; ct_text t = ct_cat(2, parts); ct_free(from); from = ct_cpath(t); drop_T(&t);
    fd = open(from, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600); if (fd < 0 && errno != EEXIST) break;
  }
  if (fd < 0) { r.e = ct_os_fail(path); ct_free(to); ct_free(from); return r; }
  bool ok = true;
  for (int64_t done = 0; ok && done < data.len;) { ssize_t k = write(fd, data.p + done, (size_t)(data.len - done)); if (k >= 0) done += k; else ok = errno == EINTR; }
  ok = ok && !fsync(fd); int e = errno; if (close(fd) && ok) { ok = false; e = errno; } errno = e;
  if (ok) ok = !rename(from, to); if (!ok) { e = errno; unlink(from); errno = e; }
  ok = ok && ct_sync_folder(path); if (!ok) r.e = ct_os_fail(path);
  ct_free(to); ct_free(from); return r;
}
#endif
#endif
#ifdef CT_USE_rt_remove
#ifdef __wasm__
CT_NO_FILES(ty_FB, rt_remove, ct_text path)
#else
static ty_FB rt_remove(ct_text path) {
  ty_FB r = { 0 }; if (!CT_GOES_ON()) { r.e = ct_fail(CT_T("stopped, because the result is no longer needed")); return r; }
  char *n = ct_cpath(path); int bad = unlink(n); ct_free(n);
  if (bad && errno == ENOENT) return r; if (bad || !ct_sync_folder(path)) r.e = ct_os_fail(path); else r.v = true; return r;
}
#endif
#endif
#ifdef CT_USE_rt_folder
#ifdef __wasm__
CT_NO_FILES(ty_FB, rt_folder, ct_text path)
#else
static ty_FB rt_folder(ct_text path) {
  ty_FB r = { 0 }; struct stat s; char *n = ct_cpath(path); int bad = mkdir(n, 0700), e = errno;
  if (bad && e == EEXIST && !stat(n, &s) && S_ISDIR(s.st_mode)) { ct_free(n); return r; }
  ct_free(n); errno = e; if (bad || !ct_sync_folder(path)) r.e = ct_os_fail(path); else r.v = true; return r;
}
#endif
#endif
#ifdef CT_USE_rt_lock
#ifdef __wasm__
CT_NO_FILES(ty_FI, rt_lock, ct_text path)
#else
#include <sys/file.h>
static void ct_lock_back(ct_hold *h) { close((int)h->n); }
/* The system gives the lock back when the program ends, even after a crash. */
static ty_FI rt_lock(ct_text path) {
  ty_FI r = { 0 }; char *n = ct_cpath(path); int fd = open(n, O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600); ct_free(n);
  if (fd < 0) { r.e = ct_os_fail(path); return r; } int bad; do bad = flock(fd, LOCK_EX | LOCK_NB); while (bad && errno == EINTR);
  if (bad) { if (errno == EWOULDBLOCK) { ct_text parts[2] = { path, CT_T(" is in use by another program") }; r.e = ct_fail(ct_cat(2, parts)); } else r.e = ct_os_fail(path); close(fd); return r; }
  ct_take_hold(ct_lock_back, NULL, NULL)->n = fd; r.v = fd; return r;
}
#endif
#endif
#ifdef CT_USE_rt_unlock
static bool rt_unlock(int64_t id) {
#ifndef __wasm__
  for (ct_hold *h = ct_holds; h; h = h->below) if (h->back == ct_lock_back && h->n == id) { ct_put_back(h); return true; }
#endif
  return false;
}
#endif
