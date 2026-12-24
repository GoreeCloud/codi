/* Uses connections through a library: from several threads, after a call that was cut short, and without leaving files open. */
#include "home.h"
#include <dirent.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>

static int broken;
static void check(int good, const char *what) { if (!good) { __atomic_add_fetch(&broken, 1, __ATOMIC_RELAXED); printf("FAIL %s\n", what); } }
static int is(codi_text t, const char *want) { return t.len == (int64_t)strlen(want) && !memcmp(t.data, want, strlen(want)); }
static int files(void) { int n = 0; DIR *d = opendir("/proc/self/fd"); if (!d) return 0; while (readdir(d)) n++; closedir(d); return n; }
static void *talk(void *x) {
  for (int i = 0; i < 20; i++) { codi_text t = { 0 }, e = { 0 }; int code = home_talk(100, &t, &e); check(code == CODI_OK && is(t, "100 lines, 790 bytes"), "a conversation"); if (code) printf("%.*s\n", (int)e.len, e.data); home_text_free(&t); home_text_free(&e); }
  return x;
}
int main(void) {
  pthread_t p[4]; codi_text e = { 0 }; int64_t r = 0;
  talk(0); int before = files();
  for (int i = 0; i < 4; i++) if (pthread_create(&p[i], 0, talk, 0)) return 1;
  for (int i = 0; i < 4; i++) pthread_join(p[i], 0);
  for (int i = 0; i < 10; i++) {
    check(home_crash(0, &r, &e) == CODI_STOPPED, "a crash with open connections"); home_text_free(&e);
    check(home_wait(20, &r, &e) == CODI_ERROR && is(e, "this took longer than 20 ms"), "a wait that takes too long"); home_text_free(&e);
    check(home_cancel((codi_text){ "why", 3, 0 }, &r, &e) == CODI_ERROR && is(e, "why"), "a wait that is cancelled"); home_text_free(&e);
  }
#ifdef __ANDROID__
  { codi_text t = { 0 }, none = { "", 0, 0 }; check(home_safe(none, none, none, &t, &e) == CODI_ERROR && is(e, "encryption on Android needs the Kotlin file that `--kotlin` writes"), "without Kotlin there is no encryption"); home_text_free(&e); }
#endif
  { codi_text t = { 0 }; check(home_web(60, &t, &e) == CODI_OK && is(t, "all answered"), "web pages"); if (!is(t, "all answered")) printf("%.*s %.*s\n", (int)t.len, t.data, (int)e.len, e.data); home_text_free(&t); home_text_free(&e); }
  talk(0); check(files() == before, "no file stays open");
  puts(broken ? "broken" : "all is well"); return broken != 0;
}
