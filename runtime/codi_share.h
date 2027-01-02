/* Values that running tasks share, behind `tasks.share`. A value is only ever replaced as a whole, so whoever has read one keeps
   what it read. Every change counts up `seen`, which is how a task notices that somebody else was faster. */
typedef struct { int64_t id, seen; void *value; } ct_cell;
static ct_cell *ct_cells; static int64_t ct_cell_room, ct_cell_count;
#ifdef __wasm__
#define CT_CELLS(...) do { __VA_ARGS__ } while (0)
#else
static pthread_mutex_t ct_cell_lock = PTHREAD_MUTEX_INITIALIZER;
#define CT_CELLS(...) do { pthread_mutex_lock(&ct_cell_lock); __VA_ARGS__ pthread_mutex_unlock(&ct_cell_lock); } while (0)
#endif
#define CT_CELL_BITS 20
#define CT_OVER CT_T("this shared value is over")
/* A value begins with how many use it: its place among the shared values counts as one, and so does every task that looks at it or is
   copying it. The last one to leave ends it, even if it was replaced long ago. */
typedef struct { int64_t users; void (*kill)(void *);
#ifdef CT_POOLS
  /* All blocks of this value. They are given back from this list, and not by counting, because a task that has crashed while it looked
     may have kept a count on any of them. So nobody may hold on to a block after leaving: whatever a task takes along is a copy. */
  ct_pool blocks;
#endif
} ct_viewed;
#define CT_VIEWED(v) ((ct_viewed *)(v) - 1)
static void ct_cell_leave(void *v) {
  if (!v || __atomic_sub_fetch(&CT_VIEWED(v)->users, 1, __ATOMIC_ACQ_REL)) return;
#ifdef CT_POOLS
  ct_viewed *h = CT_VIEWED(v); while (h->blocks.first) ct_free((char *)(h->blocks.first + 1) + CT_HEAD);
  ct_raw_free(h);
#else
  CT_VIEWED(v)->kill(v);
#endif
}
/* Only while the lock is held. */
static ct_cell *ct_cell_of(int64_t id) { int64_t i = id & ((1 << CT_CELL_BITS) - 1); return id > 0 && i < ct_cell_room && ct_cells[i].id == id ? &ct_cells[i] : NULL; }
/* Memory that belongs to no task. Gives NULL if there is none left. `p`: what is made larger, or NULL. */
static void *ct_apart(void *p, int64_t n) {
#ifdef CT_POOLS
  ct_pool *in = ct_pool_now; ct_pool_now = NULL; p = ct_raw_realloc(p, n); ct_pool_now = in; return p;
#else
  return ct_raw_realloc(p, n);
#endif
}
static void ct_cell_end(int64_t id) {
  void *v = NULL; CT_CELLS(ct_cell *c = ct_cell_of(id); if (c) { v = c->value; *c = (ct_cell){ 0 }; }); ct_cell_leave(v);
}
#if defined(CT_HANDS) && !defined(__wasm__)
static void ct_cell_back(ct_hold *h) { ct_cell_end(h->n); }
/* A look or a copy ends, also if it has crashed. */
static void ct_look_back(ct_hold *h) { ct_cell_leave(h->on); }
#endif
/* Room for a value of `n` bytes that is to be shared. `kill` ends it. */
static void *ct_cell_room_for(int64_t n, void (*kill)(void *)) { ct_viewed *v = ct_apart(NULL, n + (int64_t)sizeof *v); if (!v) ct_trap("out of memory", 0); *v = (ct_viewed){ .users = 1, .kill = kill }; return v + 1; }
/* `value` is in such a room. Gives 0 if there are too many. */
static int64_t ct_cell_new(void *value) {
  int64_t id = 0;
  CT_CELLS(
    int64_t i = 0; while (i < ct_cell_room && ct_cells[i].id) i++;
    if (i == ct_cell_room && i < 1 << CT_CELL_BITS) { int64_t room = i ? i * 2 : 16; ct_cell *more = ct_apart(ct_cells, room * (int64_t)sizeof *more); if (more) { memset(more + i, 0, (size_t)(room - i) * sizeof *more); ct_cells = more; ct_cell_room = room; } }
    if (i < ct_cell_room) { id = ++ct_cell_count << CT_CELL_BITS | i; ct_cells[i] = (ct_cell){ id, 1, value }; }
  );
#if defined(CT_HANDS) && !defined(__wasm__)
  if (id) ct_take_hold(ct_cell_back, NULL, NULL)->n = id;
#endif
  return id;
}
#ifdef CT_USE_rt_cell_end
static bool rt_cell_end(int64_t id) {
#if defined(CT_HANDS) && !defined(__wasm__)
  for (ct_hold *h = ct_holds; h; h = h->below) if (h->back == ct_cell_back && h->n == id) { ct_put_back(h); return true; }
#endif
  ct_cell_end(id); return true;
}
#endif
#ifdef CT_USE_rt_cell_seen
static ty_FI rt_cell_seen(int64_t id) { ty_FI r = { 0 }; CT_CELLS(ct_cell *c = ct_cell_of(id); if (c) r.v = c->seen;); if (!r.v) r.e = ct_fail(CT_OVER); return r; }
#endif
