/* Uses the notes library the way a C or C++ program would. Prints one line per result. */
#include "notes.h"
#include <pthread.h>
#include <stdio.h>
#include <string.h>
static codi_text T(const char *s) { codi_text t = { s, (int64_t)strlen(s), NULL }; return t; }
static void say(const char *what, int code, codi_text *t) { printf("%s: %d %.*s\n", what, code, (int)t->len, t->len ? t->data : ""); notes_text_free(t); }
static void *work(void *p) {
  int64_t *sum = (int64_t *)p; notes_book *shared = *(notes_book **)(sum + 1);
  for (int i = 0; i < 3000; i++) {
    notes_book *b; codi_text r, e; int64_t n;
    if (notes_book_parse(T("a\nb\nc"), &b, NULL)) return NULL;
    notes_book_add_line(b, T("d"), NULL); notes_book_size(b, &n, NULL); *sum += n;
    notes_book_add_line(shared, T("x"), NULL); notes_book_line(shared, 0, &r, NULL); notes_text_free(&r);
    if (notes_deep(3, &n, &e) == CODI_STOPPED) *sum += 1;
    notes_text_free(&e); notes_book_free(b);
  }
  return NULL;
}
int main(void) {
  int64_t n; double d; bool b; codi_text t, e; notes_book *x, *y, *z; notes_mood *m, *k; int c;
  c = notes_add(2, 3, &n, NULL); printf("add: %d %lld\n", c, (long long)n);
  c = notes_half(5, &d, NULL); printf("half: %d %g\n", c, d);
  c = notes_both(true, true, &b, NULL); printf("both: %d %d\n", c, b);
  c = notes_shout(T("hi"), &t, NULL); say("shout", c, &t);
  c = notes_hello(&t, NULL); say("hello", c, &t); notes_text_free(&t); notes_text_free(NULL);
  { char own[] = "mine"; c = notes_echo(T(own), &t, NULL); own[0] = 'X'; say("echo", c, &t); }
  { codi_text empty = { NULL, 0, NULL }; c = notes_echo(empty, &t, NULL); say("empty", c, &t); }
  c = notes_number(T("41"), &n, &e); printf("number: %d %lld\n", c, (long long)n);
  c = notes_number(T("x1"), &n, &e); printf("%lld ", (long long)n); say("not a number", c, &e);
  c = notes_number(T("x1"), &n, NULL); printf("no error wanted: %d\n", c);
  c = notes_check(-1, &e); say("check", c, &e); c = notes_check(1, &e); say("check", c, &e); c = notes_nothing(&e); say("nothing", c, &e);
  c = notes_add(INT64_MAX, 1, &n, &e); say("overflow", c, &e); c = notes_deep(5, &n, &e); say("deep", c, &e);
  c = notes_book_parse(T(""), &x, &e); printf("%s ", x ? "a book" : "no book"); say("parse", c, &e);
  c = notes_book_parse(T("Trip\nbread\nmap"), &x, &e); say("parse", c, &e);
  notes_book_add_line(x, T("socks"), NULL); notes_book_size(x, &n, NULL); printf("size: %lld\n", (long long)n);
  c = notes_book_line(x, 2, &t, &e); say("line", c, &t); c = notes_book_line(x, 3, &t, &e); say("line 3", c, &e);
  c = notes_book_joined(x, x, &y, &e); say("joined", c, &e); notes_book_size(y, &n, NULL); printf("size: %lld\n", (long long)n);
  c = notes_book_take_all(x, x, &n, &e); printf("take_all from itself: %d %lld\n", c, (long long)n); notes_book_line(x, 5, &t, NULL); say("line", 0, &t);
  c = notes_book_swap(x, y, &e); say("swap", c, &e); notes_book_title(x, &t, NULL); say("title", 0, &t); c = notes_book_swap(x, x, &e); say("swap with itself", c, &e);
  c = notes_book_break_off(x, &e); say("break_off", c, &e); notes_book_size(x, &n, NULL); printf("still usable: %lld\n", (long long)n);
  c = notes_book_busy(x, 4, &m, NULL); notes_book_free(x); notes_mood_level(m, &n, NULL); printf("mood outlives its book: %d %lld\n", c, (long long)n);
  notes_book_mood(y, &k, NULL); notes_mood_level(k, &n, NULL); printf("calm: %lld\n", (long long)n); notes_mood_free(k); notes_mood_free(m); notes_mood_free(NULL); notes_book_free(NULL);
  c = notes_book_size(NULL, &n, &e); say("NULL book", c, &e); c = notes_book_size(y, NULL, &e); say("NULL result", c, &e);
  { codi_text bad = { NULL, 5, NULL }; c = notes_shout(bad, &t, &e); say("bad text", c, &e); bad.data = "x"; bad.len = -1; c = notes_shout(bad, &t, &e); say("bad length", c, &e); }
  c = notes_sha256(T("/no/such/file"), &t, &e); say("sha256", c, &e);
  c = notes_keep(7, T(""), false, &n, NULL); printf("keep: %d %lld\n", c, (long long)n);
  notes_book_new(T("shared"), &z, NULL); { struct { int64_t sum; notes_book *b; } w[4]; pthread_t th[4]; int64_t all = 0;
    for (int i = 0; i < 4; i++) { w[i].sum = 0; w[i].b = z; pthread_create(&th[i], NULL, work, &w[i]); } for (int i = 0; i < 4; i++) { pthread_join(th[i], NULL); all += w[i].sum; }
    notes_book_size(z, &n, NULL); printf("four threads: %lld %lld\n", (long long)all, (long long)n); }
  notes_book_free(y); notes_book_free(z); return 0;
}
