/* Several tasks at once, for programs that use `std.tasks`. The rule for all of it: the answer is the one that doing them
   one after another would give. So a task that fails or has to stop only cancels those that come after it, and the ones
   before it go on, because one of them may fail as well, and then its error is the answer.

   A group is one call that runs tasks, or a limit on time. A task is wanted as long as no earlier task of its group has
   ended it, and no limit has passed, in its own group and in all the groups around that. */
typedef struct ct_group { struct ct_group *up; int64_t place, n, next, least, until; } ct_group;
enum { CT_SKIPPED, CT_DONE, CT_FAILED, CT_TRAPPED };
typedef struct { int state, at; const char *what; } ct_end;
typedef struct { ct_group g; int (*item)(void *all, int64_t i); void *all; ct_end *ends; struct ct_pool *pool; } ct_work;
/* The group that this thread works in, and which of its tasks this is. */
static CT_LOCAL ct_group *ct_in; static CT_LOCAL int64_t ct_at;
#define CT_UNWANTED CT_T("stopped, because the result is no longer needed")

static bool ct_wanted(void) {
  int64_t i = ct_at;
  for (ct_group *g = ct_in; g; i = g->place, g = g->up) if (__atomic_load_n(&g->least, __ATOMIC_ACQUIRE) < i || (g->until && ct_clock() >= g->until)) return false;
  return true;
}
#ifndef __wasm__
#include <sched.h>
/* Wakes tasks that sleep, so that a cancelled one ends at once. */
static pthread_mutex_t ct_bell_lock = PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t ct_bell; static pthread_once_t ct_bell_once = PTHREAD_ONCE_INIT;
static void ct_bell_make(void) {
  pthread_condattr_t a; pthread_condattr_init(&a);
#ifndef __APPLE__
  pthread_condattr_setclock(&a, CLOCK_MONOTONIC);
#endif
  pthread_cond_init(&ct_bell, &a); pthread_condattr_destroy(&a);
}
#endif
#if defined(CT_NET) && !defined(__wasm__)
/* The same for tasks that wait for a connection. All of them listen to one pipe, because files are scarce. Once it has rung it
   stays that way for those who hold it, new ones get another, and the last to leave it closes it. */
typedef struct { int in, out, users; } ct_rope;
static ct_rope *ct_rope_now;
static void ct_ring(void) { if (ct_rope_now && ct_rope_now->users) { ssize_t n = write(ct_rope_now->out, "", 1); (void)n; ct_rope_now = NULL; } }
static void ct_close_down_to(int mark); static CT_LOCAL int ct_opened;
#define CT_OPENED() ct_opened
#else
#define ct_ring() ((void)0)
#define CT_OPENED() 0
#define ct_close_down_to(mark) ((void)(mark))
#endif
#if defined(CT_HANDS) && !defined(__wasm__)
/* What this thread has in hand, the latest first: databases, changes, questions, and connections that are kept for others. A task
   that crashes puts all of it back. `back` does that, for what is at `on`, `with` and `n`. */
typedef struct ct_hold { struct ct_hold *below; void (*back)(struct ct_hold *); void *on, *with; int64_t n; } ct_hold;
static CT_LOCAL ct_hold *ct_holds;
static void ct_put_all(ct_hold *mark) { while (ct_holds && ct_holds != mark) { ct_hold *h = ct_holds; ct_holds = h->below; h->back(h); free(h); } }
static ct_hold *ct_take_hold(void (*back)(ct_hold *), void *on, void *with) { ct_hold *h = malloc(sizeof *h); if (!h) ct_trap("out of memory", 0); *h = (ct_hold){ ct_holds, back, on, with, 0 }; ct_holds = h; return h; }
/* Puts back one thing. It is the latest one, unless a program did something odd with a value that it kept. */
static void ct_put_back(ct_hold *h) { for (ct_hold **p = &ct_holds; *p; p = &(*p)->below) if (*p == h) { *p = h->below; h->back(h); free(h); return; } }
/* For waits that look now and then whether they are still wanted. */
#ifdef __APPLE__
#define CT_BELL_CLOCK CLOCK_REALTIME
static void ct_new_bell(pthread_cond_t *c) { pthread_cond_init(c, NULL); }
#else
#define CT_BELL_CLOCK CLOCK_MONOTONIC
static void ct_new_bell(pthread_cond_t *c) { pthread_condattr_t a; pthread_condattr_init(&a); pthread_condattr_setclock(&a, CLOCK_MONOTONIC); pthread_cond_init(c, &a); pthread_condattr_destroy(&a); }
#endif
#define CT_HOLDS() ct_holds
#else
#define CT_HOLDS() NULL
#define ct_put_all(mark) ((void)(mark))
#endif
static void ct_end_from(ct_group *g, int64_t i) {
  int64_t now = __atomic_load_n(&g->least, __ATOMIC_RELAXED);
  while (i < now && !__atomic_compare_exchange_n(&g->least, &now, i, false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED)) { }
#ifndef __wasm__
  if (i + 1 >= g->n) return; /* There is nobody after it to tell. */
  pthread_once(&ct_bell_once, ct_bell_make); pthread_mutex_lock(&ct_bell_lock); pthread_cond_broadcast(&ct_bell); ct_ring(); pthread_mutex_unlock(&ct_bell_lock);
#endif
}
/* Takes the next task until there are none, or none that is still wanted. */
static void ct_do(ct_work *w) {
  ct_group *in = ct_in; int64_t at = ct_at;
  for (;;) {
    int64_t i = __atomic_fetch_add(&w->g.next, 1, __ATOMIC_RELAXED);
    if (i >= w->g.n || i > __atomic_load_n(&w->g.least, __ATOMIC_ACQUIRE)) break;
    ct_in = &w->g; ct_at = i;
#ifdef __wasm__
    w->ends[i].state = w->item(w->all, i) ? CT_FAILED : CT_DONE;
#else
    /* A mistake such as an overflow is kept until it is known whether it is the first thing that went wrong. What the
       task held at that moment is given back only where the program goes on, by `rt_alone`. */
    ct_jump here, *around = ct_out; ct_wait *waiting = ct_waiting; int depth = ct_depth, opened = CT_OPENED(); void *holds = CT_HOLDS();
    ct_out = &here;
    if (!_setjmp(here.back)) w->ends[i].state = w->item(w->all, i) ? CT_FAILED : CT_DONE;
    else { w->ends[i] = (ct_end){ CT_TRAPPED, here.at, here.what }; ct_depth = depth; ct_waiting = waiting; ct_close_down_to(opened); ct_put_all(holds); }
    ct_out = around;
#endif
    if (w->ends[i].state != CT_DONE) ct_end_from(&w->g, i);
  }
  ct_in = in; ct_at = at;
}
#ifndef __wasm__
#ifdef CT_POOLS
static void ct_pool_start(ct_pool *p) { *p = (ct_pool){ ct_pool_now }; pthread_mutex_init(&p->lock, NULL); ct_pool_now = p; }
/* Says for this piece of work, and all around it, that `n` more threads can give back what they hold. */
static void ct_pool_share(int n) { for (ct_pool *p = ct_pool_now; p; p = p->up) __atomic_add_fetch(&p->shared, n, __ATOMIC_RELAXED); }
/* Ends a piece of work. After a crash inside, all that is left is given back, unless `keeps` says that it belongs to a result. An
   error is moved out before that. In all other cases what is left belongs to the work around it. */
static ct_text *ct_pool_end(ct_pool *p, bool crashed, bool keeps, ct_text *e) {
  bool lost = crashed || __atomic_load_n(&p->lost, __ATOMIC_RELAXED), drop = lost && (crashed || e || !keeps); ct_pool_now = p->up;
  if (lost && p->up) __atomic_store_n(&p->up->lost, 1, __ATOMIC_RELAXED);
  if (drop && e) e = ct_fail(ct_copy_text(e->p, e->len));
  while (p->first) { ct_block *b = p->first; if (drop) ct_free((char *)(b + 1) + CT_HEAD); else { ct_unlink(b); ct_link(b, p->up); } }
  pthread_mutex_destroy(&p->lock); return e;
}
static void *ct_thread(void *w) { ct_pool_now = ((ct_work *)w)->pool; ct_do(w); return NULL; }
#else
#define ct_pool_share(n) ((void)0)
static void *ct_thread(void *w) { ct_do(w); return NULL; }
#endif
static int ct_threads;
#define CT_MOST_THREADS 256
#endif
/* Runs `item` for 0 to n - 1, at most `most` at a time, and gives the first one that did not succeed, or n. This thread
   works too, so there is progress even if the system gives no more threads. */
static int64_t ct_run_tasks(int64_t n, int64_t most, int (*item)(void *, int64_t), void *all, ct_end *ends) {
  ct_work w = { { ct_in, ct_at, n, 0, n, 0 }, item, all, ends };
#ifdef __wasm__
  (void)most; ct_do(&w);
#else
  pthread_t t[CT_MOST_THREADS]; int made = 0; int64_t more = (most < n ? most : n) - 1; bool mine = false; pthread_attr_t a;
  if (more > 0) {
    ct_key(); /* The key for hashing is made before others could try to. */
    if (!ct_many) { ct_many = 1; mine = true; }
#ifdef CT_POOLS
    w.pool = ct_pool_now;
#endif
    ct_pool_share(1); pthread_attr_init(&a); pthread_attr_setstacksize(&a, 8 << 20);
    while (made < more) {
      if (__atomic_add_fetch(&ct_threads, 1, __ATOMIC_RELAXED) >= CT_MOST_THREADS || pthread_create(&t[made], &a, ct_thread, &w)) { __atomic_sub_fetch(&ct_threads, 1, __ATOMIC_RELAXED); break; }
      made++;
    }
    pthread_attr_destroy(&a);
  }
  ct_do(&w);
  for (int i = 0; i < made; i++) { pthread_join(t[i], NULL); __atomic_sub_fetch(&ct_threads, 1, __ATOMIC_RELAXED); }
  if (more > 0) ct_pool_share(-1);
  if (mine) ct_many = 0;
#endif
  return w.g.least;
}

/* A limit on time is a group with one task: what runs until the limit is taken away again. */
#ifdef CT_USE_rt_limit
static int64_t rt_limit(int64_t ms) {
  ct_group *g = ct_alloc(sizeof *g); int64_t now = ct_clock();
  *g = (ct_group){ ct_in, ct_at, 1, 1, 1, ms < 0 ? now : ms > INT64_MAX - now ? INT64_MAX : now + ms }; if (!g->until) g->until = 1;
  ct_in = g; ct_at = 0; return 0;
}
#endif
#ifdef CT_USE_rt_unlimit
/* Says whether the limit had passed. */
static bool rt_unlimit(void) { ct_group *g = ct_in; bool late = ct_clock() >= g->until; ct_in = g->up; ct_at = g->place; ct_free(g); return late; }
#endif
#ifdef CT_USE_rt_wanted
static bool rt_wanted(void) { return ct_wanted(); }
#endif
/* What a program that stops would have said, as an error. */
static ct_text *ct_stop_text(ct_end e) {
#ifdef __wasm__
  (void)e; return ct_fail(CT_T("")); /* There the program just stops. */
#else
  char b[24]; const char *f = ct_files[e.at >> 20]; ct_text n = { b, ct_itoa(e.at & 0xfffff, b), 0 }, w = { e.what, (int64_t)strlen(e.what), 0 };
  if (!e.at) return ct_fail(ct_copy_text(w.p, w.len));
  ct_text p[6] = { CT_T("stopped at "), { f, (int64_t)strlen(f), 0 }, CT_T(", line "), n, CT_T(": "), w }; return ct_fail(ct_cat(6, p));
#endif
}
