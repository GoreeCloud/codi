/* Follows the plans on standard input, one on each line, and says how each ended. With "together" as its argument, four
   threads call the library at once. */
#include "plans.h"
#include <dirent.h>
#include <locale.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef BLOCKS
int64_t plans_blocks(void);
#endif
static char *line[100000], *answer[100000]; static int lines, next, broken;
static void follow(int i) {
  codi_text plan = { line[i], (int64_t)strlen(line[i]), 0 }, r, e; int code = plans_run(plan, &r, &e); codi_text *t = code ? &e : &r;
  answer[i] = malloc((size_t)t->len + 20); if (!answer[i]) exit(1);
  sprintf(answer[i], "%d %.*s", code, (int)t->len, t->data ? t->data : ""); plans_text_free(t);
}
static void *some(void *x) { int i; while ((i = __atomic_fetch_add(&next, 1, __ATOMIC_RELAXED)) < lines) follow(i); return x; }
static void check(int good, const char *what) { if (!good) { broken++; printf("FAIL %s\n", what); } }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static int threads(void) { int n = -2; DIR *d = opendir("/proc/self/task"); if (!d) return 0; while (readdir(d)) n++; closedir(d); return n; }
static void nap(void) { struct timespec w = { 0, 1000000 }; nanosleep(&w, 0); }
/* Linux may still list a thread for a moment after it has ended and `pthread_join` has returned. */
static int back_to(int before) { for (int i = 0; i < 2000 && threads() > before; i++) nap(); return threads() == before; }
static void *nothing(void *x) { return x; }

int main(int argc, char **argv) {
  (void)argv; static char b[1 << 20]; int before; pthread_t p[4]; codi_text e = { 0 }, t = { 0 }; int64_t r = 0; double start;
  /* A sanitizer adds a thread of its own once there is another one. */
  if (pthread_create(p, 0, nothing, 0)) return 1;
  pthread_join(p[0], 0); for (int i = 0; i < 50; i++) nap(); before = threads();
  /* The first maps, on several threads at once. */
  check(plans_maps(200, &r, &e) == 0 && r == 200, "maps in tasks"); check(plans_longer(200, &r, &e) == 0 && r == 200, "values that tasks share stay as they are");
  setlocale(LC_ALL, ""); /* The first numbers with a point, on several threads at once. */
  check(plans_floats(200, &t, &e) == 0 && t.len > 11 && !memcmp(t.data, "0.5 1.5 2.5 ", 12), "numbers with a point"); plans_text_free(&t);
  start = now(); check(plans_late(30, 20000, &r, &e) == CODI_ERROR && e.len == 27 && !memcmp(e.data, "this took longer than 30 ms", 27), "a limit on time"); plans_text_free(&e);
  check(now() - start < 10000, "work that is too late ends soon");
  check(plans_late(20000, 5, &r, &e) == CODI_OK && r == 5, "work that is in time");
  /* The limit of a call that was cut short must not be there for the next one. */
  check(plans_cut_short(0, &r, &e) == CODI_STOPPED, "cut short"); plans_text_free(&e);
  { struct timespec w = { 0, 60000000 }; nanosleep(&w, 0); } check(plans_late(20000, 5, &r, &e) == CODI_OK, "the next call after one that was cut short");
#ifdef BLOCKS
  int64_t held = plans_blocks(); /* A call that is cut short keeps some, so there are none of those from here on. */
#endif
  while (fgets(b, sizeof b, stdin) && lines < 100000) { b[strcspn(b, "\n")] = 0; line[lines++] = strdup(b); }
  if (argc > 1) { for (int i = 0; i < 4; i++) if (pthread_create(&p[i], 0, some, 0)) return 1; for (int i = 0; i < 4; i++) pthread_join(p[i], 0); } else some(0);
  check(back_to(before), "no thread is left behind");
  for (int i = 0; i < lines; i++) puts(answer[i]);
#ifdef BLOCKS
  check(plans_blocks() == held, "all memory is given back");
#endif
  return broken != 0;
}
