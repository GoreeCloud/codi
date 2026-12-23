/* Lets one call to the system fail, or ends the program there as if it was killed. FAULT_AT is the number of the call, counted
   over all that change a file; FAULT_HOW is an error number, or 0 to end the program. FAULT_COUNT is a file for how many there were.
   FAULT_NO_SQLITE hides the library. FAULT_LOG is a file for everything that reaches the disk, in order. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdarg.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
static long seen, at = -1; static int how;
static FILE *tape; static pthread_mutex_t tape_lock = PTHREAD_MUTEX_INITIALIZER;
__attribute__((constructor)) static void start(void) { const char *a = getenv("FAULT_AT"), *h = getenv("FAULT_HOW"); if (a) at = atol(a); if (h) how = atoi(h); const char *l = getenv("FAULT_LOG"); if (l) tape = fopen(l, "w"); }
__attribute__((destructor)) static void end(void) { const char *f = getenv("FAULT_COUNT"); if (f) { FILE *o = fopen(f, "w"); if (o) { fprintf(o, "%ld\n", __atomic_load_n(&seen, __ATOMIC_RELAXED)); fclose(o); } } }
static int now(void) { if (__atomic_add_fetch(&seen, 1, __ATOMIC_RELAXED) != at) return 0; if (!how) { kill(getpid(), SIGKILL); for (;;) pause(); } errno = how; return 1; }
static void note(const char *what, int fd, const char *path, const char *to, long long at, const void *data, size_t n) {
  char link[64], name[4096]; if (!tape) return;
  if (fd >= 0) { snprintf(link, sizeof link, "/proc/self/fd/%d", fd); ssize_t k = readlink(link, name, sizeof name - 1); name[k > 0 ? k : 0] = 0; path = name; }
  pthread_mutex_lock(&tape_lock); fprintf(tape, "%s\t%s\t%s\t%lld\t", what, path, to ? to : "", at); for (size_t i = 0; i < n; i++) fprintf(tape, "%02x", ((const unsigned char *)data)[i]);
  fputc('\n', tape); fflush(tape); pthread_mutex_unlock(&tape_lock);
}
#define REAL(name) static __typeof__(name) *real; if (!real) real = dlsym(RTLD_NEXT, #name)
static int file(int fd) { return fd > 2; }
ssize_t pwrite64(int fd, const void *b, size_t n, off64_t o) { REAL(pwrite64); if (file(fd) && now()) { if (how == ENOSPC && n > 1) { ssize_t k = real(fd, b, n / 2, o); if (k > 0) return k; } return -1; } ssize_t r = real(fd, b, n, o); if (r > 0) note("write", fd, NULL, NULL, o, b, (size_t)r); return r; }
ssize_t pwrite(int fd, const void *b, size_t n, off_t o) { return pwrite64(fd, b, n, o); }
ssize_t write(int fd, const void *b, size_t n) { REAL(write); if (file(fd) && now()) return -1; return real(fd, b, n); }
int fsync(int fd) { REAL(fsync); if (now()) return -1; note("sync", fd, NULL, NULL, 0, NULL, 0); return real(fd); }
int fdatasync(int fd) { REAL(fdatasync); if (now()) return -1; note("sync", fd, NULL, NULL, 0, NULL, 0); return real(fd); }
int ftruncate64(int fd, off64_t n) { REAL(ftruncate64); if (now()) return -1; note("cut", fd, NULL, NULL, n, NULL, 0); return real(fd, n); }
int ftruncate(int fd, off_t n) { return ftruncate64(fd, n); }
int unlink(const char *p) { REAL(unlink); if (now()) return -1; note("unlink", -1, p, NULL, 0, NULL, 0); return real(p); }
int rename(const char *a, const char *b) { REAL(rename); if (now()) return -1; note("rename", -1, a, b, 0, NULL, 0); return real(a, b); }
static int opened(const char *p, int flags, int (*real)(const char *, int, ...), mode_t mode) { struct stat s; int new = (flags & O_CREAT) && stat(p, &s), fd = real(p, flags, mode); if (fd >= 0 && new) note("make", fd, NULL, NULL, 0, NULL, 0); return fd; }
#define OPEN(name) int name(const char *p, int flags, ...) { static int (*real)(const char *, int, ...); if (!real) real = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, #name); va_list v; va_start(v, flags); mode_t m = (flags & O_CREAT) ? va_arg(v, mode_t) : 0; va_end(v); return opened(p, flags, real, m); }
OPEN(open) OPEN(open64)
size_t fwrite(const void *b, size_t s, size_t n, FILE *f) { REAL(fwrite); if (f == stderr || f == stdout) note("said", -1, "", NULL, 0, b, s * n); return real(b, s, n, f); }
void *dlopen(const char *f, int m) { REAL(dlopen); return f && getenv("FAULT_NO_SQLITE") && strstr(f, "sqlite") ? NULL : real(f, m); }
