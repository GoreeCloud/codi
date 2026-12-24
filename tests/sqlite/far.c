/* A program for far.codi. `far play FILE` does what the lines on standard input say. `far move FILE FIRST COUNT THREADS` makes
   moves in a bank until it is stopped, and says each one that is done. */
#include "far.h"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static codi_text path; static int64_t next, last; static int bad;
static int say(int code, codi_text *e) { if (code) { fprintf(stderr, "%.*s\n", (int)e->len, e->data); far_text_free(e); __atomic_store_n(&bad, 1, __ATOMIC_RELAXED); } return code; }
static void *moves(void *x) {
  for (int64_t n; (n = __atomic_fetch_add(&next, 1, __ATOMIC_RELAXED)) < last;) {
    bool done = false; codi_text e; if (say(far_move(path, n, &done, &e), &e)) return x;
    if (done) { printf("done %lld\n", (long long)n); fflush(stdout); }
  }
  return x;
}
int main(int argc, char **argv) {
  if (argc < 3) return 2;
  path = (codi_text){ argv[2], (int64_t)strlen(argv[2]), 0 };
  if (!strcmp(argv[1], "move") && argc == 6) {
    next = atoll(argv[3]); last = next + atoll(argv[4]); int k = atoi(argv[5]); pthread_t t[16]; if (k > 16) return 2;
    for (int i = 0; i < k; i++) if (pthread_create(&t[i], NULL, moves, NULL)) return 2;
    for (int i = 0; i < k; i++) pthread_join(t[i], NULL); return bad;
  }
  size_t have = 0, room = 1 << 20; char *all = malloc(room); if (!all) return 2;
  for (size_t n; (n = fread(all + have, 1, room - have, stdin)) > 0;) { have += n; if (have == room) { all = realloc(all, room *= 2); if (!all) return 2; } }
  codi_text r, e; if (say(far_play(path, (codi_text){ all, (int64_t)have, 0 }, &r, &e), &e)) return 1;
  fwrite(r.data, 1, (size_t)r.len, stdout); far_text_free(&r); return 0;
}
