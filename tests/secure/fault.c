/* Lets the system fail in the ways that `tests/secure.py` asks for. NO_CRYPTO hides OpenSSL, NO_GETRANDOM is an old kernel, and NO_RANDOM a
   system without any random values. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>
void *dlopen(const char *name, int how) {
  static void *(*real)(const char *, int); if (!real) real = (void *(*)(const char *, int))dlsym(RTLD_NEXT, "dlopen");
  if (getenv("NO_CRYPTO") && name && strstr(name, "libcrypto")) return NULL;
  return real(name, how);
}
long syscall(long n, ...) {
  va_list v; va_start(v, n); long a = va_arg(v, long), b = va_arg(v, long), c = va_arg(v, long), d = va_arg(v, long), e = va_arg(v, long), f = va_arg(v, long); va_end(v);
  static long (*real)(long, ...); if (!real) real = (long (*)(long, ...))dlsym(RTLD_NEXT, "syscall");
  if (n == SYS_getrandom && getenv("NO_GETRANDOM")) { errno = ENOSYS; return -1; }
  /* It may give less than was asked for, or be interrupted. */
  static int turn; if (n == SYS_getrandom && getenv("SHORT")) { if (++turn % 3 == 0) { errno = EINTR; return -1; } b = b > 7 ? 7 : b; }
  return real(n, a, b, c, d, e, f);
}
int open(const char *p, int how, ...) {
  va_list v; va_start(v, how); int mode = va_arg(v, int); va_end(v);
  static int (*real)(const char *, int, ...); if (!real) real = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open");
  if (getenv("NO_RANDOM") && !strcmp(p, "/dev/urandom")) { errno = ENOENT; return -1; }
  return real(p, how, mode);
}
