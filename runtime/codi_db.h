/* SQLite, for programs that use `std.sqlite`. It is the one that the system has, opened when it is first needed, so that its
   repairs come with the updates of the system.

   A database is one connection, and one task at a time may use it. That way a change that is half done is never seen or mixed
   up by another task. Whoever has it can use it again, as in a question asked for every row of another one. */
#ifdef __wasm__
#define CT_NO_DB(ret, name, args) static ret name args { ret r = { 0 }; r.e = ct_fail(CT_T("a web page can't open databases of this kind")); return r; }
#ifdef CT_USE_rt_db_open
CT_NO_DB(ty_FI, rt_db_open, (ct_text path))
#endif
#ifdef CT_USE_rt_db_read
CT_NO_DB(ty_FI, rt_db_read, (ct_text path))
#endif
#ifdef CT_USE_rt_db_memory
CT_NO_DB(ty_FI, rt_db_memory, (void))
#endif
#ifdef CT_USE_rt_db_copy
CT_NO_DB(ty_FN, rt_db_copy, (int64_t id, int64_t change, int64_t wait, ct_text path))
#endif
#ifdef CT_USE_rt_db_start
CT_NO_DB(ty_FI, rt_db_start, (int64_t id, int64_t change, int64_t wait, ct_text sql, int64_t values))
#endif
#ifdef CT_USE_rt_db_give
CT_NO_DB(ty_FN, rt_db_give, (int64_t st, int64_t at, int64_t kind, int64_t i, double f, ct_text t))
#endif
#ifdef CT_USE_rt_db_step
CT_NO_DB(ty_FB, rt_db_step, (int64_t st))
#endif
#ifdef CT_USE_rt_db_script
CT_NO_DB(ty_FN, rt_db_script, (int64_t id, int64_t change, int64_t wait, ct_text sql))
#endif
#ifdef CT_USE_rt_db_begin
CT_NO_DB(ty_FI, rt_db_begin, (int64_t id, int64_t change, int64_t wait))
#endif
#ifdef CT_USE_rt_db_commit
CT_NO_DB(ty_FN, rt_db_commit, (int64_t id, int64_t change))
#endif
#define CT_NO_DB_VALUE(ret, name, args) static ret name args { ret r; memset(&r, 0, sizeof r); return r; }
#ifdef CT_USE_rt_db_names
CT_NO_DB_VALUE(ty_LT, rt_db_names, (int64_t st))
#endif
#ifdef CT_USE_rt_db_kind
CT_NO_DB_VALUE(int64_t, rt_db_kind, (int64_t st, int64_t at))
#endif
#ifdef CT_USE_rt_db_int
CT_NO_DB_VALUE(int64_t, rt_db_int, (int64_t st, int64_t at))
#endif
#ifdef CT_USE_rt_db_float
CT_NO_DB_VALUE(double, rt_db_float, (int64_t st, int64_t at))
#endif
#ifdef CT_USE_rt_db_text
CT_NO_DB_VALUE(ct_text, rt_db_text, (int64_t st, int64_t at))
#endif
#ifdef CT_USE_rt_db_done
CT_NO_DB_VALUE(int64_t, rt_db_done, (int64_t st, bool last))
#endif
#ifdef CT_USE_rt_db_end
CT_NO_DB_VALUE(bool, rt_db_end, (int64_t st))
#endif
#ifdef CT_USE_rt_db_undo
CT_NO_DB_VALUE(bool, rt_db_undo, (int64_t id, int64_t change))
#endif
#ifdef CT_USE_rt_db_close
CT_NO_DB_VALUE(bool, rt_db_close, (int64_t id))
#endif
#else
#include <ctype.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

/* What is used of SQLite, by its own names. `tests/sqlite/sqlite.c` compares this with its header file. */
#define CT_SQL_LIST(X) \
  X(int, libversion_number, (void)) X(int, threadsafe, (void)) X(int, open_v2, (const char *, void **, int, const char *)) X(int, close_v2, (void *)) X(const char *, errmsg, (void *)) X(int, extended_errcode, (void *)) \
  X(int, db_config, (void *, int, ...)) X(int, busy_handler, (void *, int (*)(void *, int), void *)) X(void, progress_handler, (void *, int, int (*)(void *), void *)) \
  X(int, set_authorizer, (void *, int (*)(void *, int, const char *, const char *, const char *, const char *), void *)) X(int, get_autocommit, (void *)) X(int, changes, (void *)) X(int, total_changes, (void *)) \
  X(int64_t, last_insert_rowid, (void *)) X(void *, db_mutex, (void *)) X(void, mutex_enter, (void *)) X(void, mutex_leave, (void *)) X(int, prepare_v2, (void *, const char *, int, void **, const char **)) \
  X(int, bind_parameter_count, (void *)) X(int, bind_int64, (void *, int, int64_t)) X(int, bind_double, (void *, int, double)) X(int, bind_null, (void *, int)) \
  X(int, bind_text, (void *, int, const char *, int, void (*)(void *))) X(int, bind_blob, (void *, int, const void *, int, void (*)(void *))) X(int, step, (void *)) X(int, finalize, (void *)) \
  X(int, column_count, (void *)) X(const char *, column_name, (void *, int)) X(int, column_type, (void *, int)) X(int64_t, column_int64, (void *, int)) X(double, column_double, (void *, int)) \
  X(const void *, column_blob, (void *, int)) X(const unsigned char *, column_text, (void *, int)) X(int, column_bytes, (void *, int))
#define CT_ONE(ret, name, args) ret (*name) args;
static struct { CT_SQL_LIST(CT_ONE) } ct_sql;
#undef CT_ONE
#define CT_SQL_LEAST 3037000
#define CT_SQL_OPEN_READ 1
#define CT_SQL_OPEN_WRITE 2
#define CT_SQL_OPEN_SHARED 0x10000
#define CT_SQL_INTERRUPT 9
#define CT_SQL_AUTH 23
#define CT_SQL_ROW 100
#define CT_SQL_DONE 101
#define CT_SQL_DENY 1
#define CT_SQL_FOREIGN_KEYS 1002
#define CT_SQL_NO_EXTENSIONS 1005
#define CT_SQL_DEFENSIVE 1010
#define CT_SQL_QUOTES_DML 1013
#define CT_SQL_QUOTES_DDL 1014
#define CT_SQL_TRUST 1017
#define CT_SQL_COPY ((void (*)(void *))-1)
enum { CT_SQL_PRAGMA = 19, CT_SQL_TRANSACTION = 22, CT_SQL_ATTACH = 24, CT_SQL_DETACH = 25, CT_SQL_SAVEPOINT = 32 };

/* `depth`: how often its owner has it. `change`: the number of the change that is being made, or 0. */
#define CT_DBS 256
typedef struct { void *h; int64_t id, change, wait, since; pthread_mutex_t lock; pthread_cond_t free; pthread_t owner; int depth, wrote; int64_t came, left, took; } ct_db;
static ct_db ct_dbs[CT_DBS]; static pthread_mutex_t ct_db_lock = PTHREAD_MUTEX_INITIALIZER; static int64_t ct_db_count, ct_db_changes;
/* What this thread has in hand, the latest first: databases, changes and questions. A task that crashes puts all of it back. */
typedef struct ct_hold { struct ct_hold *below; void (*back)(struct ct_hold *); ct_db *db; void *s; int64_t before; } ct_hold;
static CT_LOCAL ct_hold *ct_holds;
/* `ct_db_own` is set while the runtime itself speaks to SQLite, which may do more than a program, and `ct_db_runs` while a
   question is answered, because VACUUM begins and ends a change of its own. `ct_db_no` says what a program may not. */
static CT_LOCAL bool ct_db_own, ct_db_runs; static CT_LOCAL const char *ct_db_no;
static void ct_put_all(ct_hold *mark) { while (ct_holds && ct_holds != mark) { ct_hold *h = ct_holds; ct_holds = h->below; h->back(h); free(h); } }
static ct_hold *ct_take_hold(void (*back)(ct_hold *), ct_db *db, void *s) { ct_hold *h = malloc(sizeof *h); if (!h) ct_trap("out of memory", 0); *h = (ct_hold){ ct_holds, back, db, s, 0 }; ct_holds = h; return h; }
/* Puts back one thing. It is the latest one, unless a program did something odd with a value that it kept. */
static void ct_put_back(ct_hold *h) { for (ct_hold **p = &ct_holds; *p; p = &(*p)->below) if (*p == h) { *p = h->below; h->back(h); free(h); return; } }

static pthread_once_t ct_sql_once = PTHREAD_ONCE_INIT; static const char *ct_sql_why = "this system has no SQLite, which `std.sqlite` needs";
static void ct_sql_load(void) {
  void *s = dlopen("libsqlite3.so.0", RTLD_NOW | RTLD_LOCAL); if (!s) return;
#define CT_ONE(ret, name, args) if (!(*(void **)&ct_sql.name = dlsym(s, "sqlite3_" #name))) return;
  CT_SQL_LIST(CT_ONE)
#undef CT_ONE
  ct_sql_why = ct_sql.libversion_number() < CT_SQL_LEAST ? "the SQLite of this system is too old; `std.sqlite` needs 3.37 or newer" : !ct_sql.threadsafe() ? "the SQLite of this system can't be used by several tasks" : NULL;
}

/* What a program may ask with PRAGMA and a value. All others would switch off a protection, or reach other files. */
static const char *const ct_pragmas[] = { "table_info", "table_xinfo", "table_list", "index_info", "index_xinfo", "index_list", "foreign_key_list", "foreign_key_check", "integrity_check", "quick_check",
  "user_version", "application_id", "auto_vacuum", "incremental_vacuum", "optimize", "cache_size", "page_size", "analysis_limit", "defer_foreign_keys", NULL };
static int ct_db_may(void *db, int what, const char *a, const char *b, const char *c, const char *d) {
  (void)db; (void)c; (void)d; if (ct_db_own) return 0;
  switch (what) {
    case CT_SQL_TRANSACTION: case CT_SQL_SAVEPOINT: if (ct_db_runs) return 0; ct_db_no = "a change is made with `db.change`, not with BEGIN, COMMIT or SAVEPOINT"; return CT_SQL_DENY;
    case CT_SQL_ATTACH: if (a && !*a) return 0; ct_db_no = "a program can't reach other files through ATTACH or VACUUM INTO; use `sqlite.open` or `db.copy_to`"; return CT_SQL_DENY;
    case CT_SQL_DETACH: return 0;
    case CT_SQL_PRAGMA: { if (!b) return 0; for (int i = 0; ct_pragmas[i]; i++) if (a && !strcasecmp(a, ct_pragmas[i])) return 0; ct_db_no = "`std.sqlite` sets this PRAGMA itself"; return CT_SQL_DENY; }
    default: return 0;
  }
}
/* Long work looks now and then whether anybody still wants it. */
static int ct_db_go_on(void *db) { (void)db; return !ct_wanted(); }
/* Another program is using the file. It may leave only short gaps, so this looks often: every 10 ms would miss most of them. */
static int ct_db_again(void *p, int n) {
  ct_db *db = p; int64_t now = ct_clock(); if (!n) db->since = now;
  if (!ct_wanted() || now - db->since >= db->wait) return 0;
  struct timespec t = { 0, n < 5 ? 1000000L : 2000000L }; nanosleep(&t, NULL); return 1;
}
static ct_text *ct_sql_says(ct_db *db, int code, const char *sql, int64_t len) {
  if ((code & 255) == CT_SQL_INTERRUPT && !ct_wanted()) return ct_fail(CT_UNWANTED);
  const char *w = (code & 255) == CT_SQL_AUTH && ct_db_no ? ct_db_no : (code & 255) == 5 || (code & 255) == 6 ? "the database is busy: something else has used it for too long" : ct_sql.errmsg(db->h);
  ct_text why = { w, (int64_t)strlen(w), 0 }; if (!sql) return ct_fail(ct_copy_text(why.p, why.len));
  int64_t n = len; bool cut = n > 160; if (cut) { n = 160; while (n && ((unsigned char)sql[n] & 0xC0) == 0x80) n--; }
  ct_text p[5] = { why, CT_T(", in `"), { sql, n, 0 }, cut ? CT_T("...") : CT_T(""), CT_T("`") }; return ct_fail(ct_cat(5, p));
}

#ifdef __APPLE__
#define CT_DB_CLOCK CLOCK_REALTIME
static void ct_db_bell(pthread_cond_t *c) { pthread_cond_init(c, NULL); }
#else
#define CT_DB_CLOCK CLOCK_MONOTONIC
static void ct_db_bell(pthread_cond_t *c) { pthread_condattr_t a; pthread_condattr_init(&a); pthread_condattr_setclock(&a, CLOCK_MONOTONIC); pthread_cond_init(c, &a); pthread_condattr_destroy(&a); }
#endif
static ct_db *ct_db_of(int64_t id) { ct_db *db = &ct_dbs[(uint64_t)id % CT_DBS]; return id > 0 && __atomic_load_n(&db->id, __ATOMIC_ACQUIRE) == id ? db : NULL; }
static int64_t ct_now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * INT64_C(1000000000) + t.tv_nsec; }
static void ct_db_leave(ct_db *db) {
  pthread_mutex_lock(&db->lock);
  if (!--db->depth) { db->left = ct_now_ns(); db->took = ct_sql.total_changes(db->h) == db->wrote ? 0 : db->left - db->came; pthread_cond_signal(&db->free); }
  pthread_mutex_unlock(&db->lock);
}
/* SQLite does not keep other programs in line: one that changes the file without a pause would shut them out. So before the next
   turn there is a gap of a tenth of what the last change took, in which they can come first. */
static void ct_db_courtesy(ct_db *db) {
  int64_t gap = db->took / 10; if (gap > 5000000) gap = 5000000; gap -= ct_now_ns() - db->left;
  if (db->took && gap > 0) { struct timespec t = { 0, (long)gap }; nanosleep(&t, NULL); }
  db->came = ct_now_ns(); db->wrote = ct_sql.total_changes(db->h);
}
/* Waits for its turn. Inside a change, every task that got the change may use it, because all of them end before it does. */
static ct_db *ct_db_enter(int64_t id, int64_t change, int64_t wait, bool *took, ct_text **e) {
  ct_db *db = ct_db_of(id); *took = false; if (!db) { *e = ct_fail(CT_T("this database is closed")); return NULL; }
  if (!change) {
    int64_t start = ct_clock(); pthread_mutex_lock(&db->lock);
    while (db->depth && !pthread_equal(db->owner, pthread_self())) {
      bool wanted = ct_wanted(); if (!wanted || ct_clock() - start >= wait) { pthread_mutex_unlock(&db->lock); *e = ct_fail(wanted ? CT_T("the database is busy: another task has used it for too long") : CT_UNWANTED); return NULL; }
      struct timespec t; clock_gettime(CT_DB_CLOCK, &t); t.tv_nsec += 10000000; if (t.tv_nsec >= 1000000000) { t.tv_nsec -= 1000000000; t.tv_sec++; }
      pthread_cond_timedwait(&db->free, &db->lock, &t);
    }
    db->owner = pthread_self(); bool first = !db->depth++; *took = true; pthread_mutex_unlock(&db->lock); if (first) ct_db_courtesy(db);
  } else if (__atomic_load_n(&db->change, __ATOMIC_ACQUIRE) != change) { *e = ct_fail(CT_T("this change is over")); return NULL; }
  __atomic_store_n(&db->wait, wait, __ATOMIC_RELAXED);
  if (__atomic_load_n(&db->change, __ATOMIC_RELAXED) && ct_sql.get_autocommit(db->h)) { if (*took) ct_db_leave(db); *took = false; *e = ct_fail(CT_T("this change was given up after an earlier error")); return NULL; }
  return db;
}
/* Something that the runtime says to SQLite. */
static int ct_db_tell(ct_db *db, const char *sql) {
  void *s = NULL; bool own = ct_db_own; ct_db_own = true; int r = ct_sql.prepare_v2(db->h, sql, -1, &s, NULL); if (!r) { while ((r = ct_sql.step(s)) == CT_SQL_ROW) { } int f = ct_sql.finalize(s); if (r == CT_SQL_DONE) r = f; }
  ct_db_own = own; return r;
}

static void ct_db_back(ct_hold *h) { ct_db *db = h->db; void *s = db->h; __atomic_store_n(&db->id, 0, __ATOMIC_RELEASE); ct_sql.close_v2(s); pthread_mutex_lock(&ct_db_lock); db->h = NULL; pthread_mutex_unlock(&ct_db_lock); }
static ct_db *ct_db_room(void) {
  ct_db *db = NULL; pthread_mutex_lock(&ct_db_lock);
  for (int i = 0; i < CT_DBS && !db; i++) if (!ct_dbs[i].h) {
    db = &ct_dbs[i]; if (!db->since) { pthread_mutex_init(&db->lock, NULL); ct_db_bell(&db->free); }
    db->h = (void *)1; db->since = 1; db->depth = 0; db->change = 0; db->wait = 5000; db->took = 0;
  }
  pthread_mutex_unlock(&ct_db_lock); return db;
}
static ct_text *ct_db_wrong(ct_text path, ct_text why) { ct_text p[4] = { CT_T("can't use "), path, CT_T(" as a database: "), why }; return ct_fail(ct_cat(4, p)); }
/* `how`: 0 to read, 1 to read and write, 2 for one in memory. A new file belongs to its owner alone. */
static ty_FI ct_db_open(ct_text path, int64_t how) {
  ty_FI r = { 0 }; pthread_once(&ct_sql_once, ct_sql_load); if (ct_sql_why) { r.e = ct_fail((ct_text){ ct_sql_why, (int64_t)strlen(ct_sql_why), 0 }); return r; }
  char *name = NULL; bool made = false;
  if (how != 2) {
    /* SQLite gives names such as ":memory:" and "file:x?mode=..." a meaning of their own. A path is only ever a path here. */
    ct_text p[2] = { path.len && path.p[0] == '/' ? CT_T("") : CT_T("./"), path }; ct_text whole = ct_cat(2, p); name = ct_cpath(whole); drop_T(&whole);
    if (!path.len || memchr(path.p, 0, (size_t)path.len)) { ct_free(name); r.e = ct_db_wrong(path, CT_T("this is not a path")); return r; }
    if (how == 1) { int fd = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600); if (fd >= 0) { made = true; close(fd); } else if (errno != EEXIST) { ct_free(name); r.e = ct_os_fail(path); return r; } }
    struct stat st; if (stat(name, &st)) { ct_free(name); r.e = ct_os_fail(path); return r; }
    if (!S_ISREG(st.st_mode)) { ct_free(name); r.e = ct_db_wrong(path, CT_T("it is not a file")); return r; }
  }
  ct_db *db = ct_db_room(); if (!db) { if (made) unlink(name); ct_free(name); r.e = ct_fail(CT_T("this program has too many databases open")); return r; }
  void *h = NULL; int code = ct_sql.open_v2(how == 2 ? ":memory:" : name, &h, (how ? CT_SQL_OPEN_WRITE : CT_SQL_OPEN_READ) | CT_SQL_OPEN_SHARED, NULL); ct_free(name);
  if (h) { db->h = h; ct_sql.progress_handler(h, 2000, ct_db_go_on, db); ct_sql.busy_handler(h, ct_db_again, db); ct_sql.set_authorizer(h, ct_db_may, db); }
  static const struct { int what, on; } set[] = { { CT_SQL_DEFENSIVE, 1 }, { CT_SQL_TRUST, 0 }, { CT_SQL_FOREIGN_KEYS, 1 }, { CT_SQL_NO_EXTENSIONS, 0 }, { CT_SQL_QUOTES_DML, 0 }, { CT_SQL_QUOTES_DDL, 0 } };
  for (size_t i = 0; !code && i < sizeof set / sizeof *set; i++) { int is = -1; code = ct_sql.db_config(h, set[i].what, set[i].on, &is); if (!code && is != set[i].on) code = 1; }
  /* `EXTRA` keeps what was answered even if the power fails right after. `secure_delete` writes over what is deleted. */
  static const char *const tell[] = { "PRAGMA secure_delete=ON", "PRAGMA synchronous=EXTRA", "PRAGMA temp_store=MEMORY", "PRAGMA mmap_size=0", "PRAGMA cell_size_check=ON", "SELECT count(*) FROM sqlite_master" };
  for (size_t i = 0; !code && i < sizeof tell / sizeof *tell; i++) code = ct_db_tell(db, tell[i]);
  if (code) {
    if (h) { ct_text *why = ct_sql_says(db, code, NULL, 0); r.e = ct_db_wrong(path, *why); drop_T(why); ct_free(why); ct_sql.close_v2(h); } else r.e = ct_fail(CT_T("out of memory"));
    pthread_mutex_lock(&ct_db_lock); db->h = NULL; pthread_mutex_unlock(&ct_db_lock); return r;
  }
  r.v = (__atomic_add_fetch(&ct_db_count, 1, __ATOMIC_RELAXED)) * CT_DBS + (db - ct_dbs); __atomic_store_n(&db->id, r.v, __ATOMIC_RELEASE); ct_take_hold(ct_db_back, db, NULL); return r;
}
#ifdef CT_USE_rt_db_open
static ty_FI rt_db_open(ct_text path) { return ct_db_open(path, 1); }
#endif
#ifdef CT_USE_rt_db_read
static ty_FI rt_db_read(ct_text path) { return ct_db_open(path, 0); }
#endif
#ifdef CT_USE_rt_db_memory
static ty_FI rt_db_memory(void) { return ct_db_open(CT_T(""), 2); }
#endif
#ifdef CT_USE_rt_db_close
static bool rt_db_close(int64_t id) { ct_db *db = ct_db_of(id); for (ct_hold *h = ct_holds; db && h; h = h->below) if (h->db == db && h->back == ct_db_back) { ct_put_back(h); return true; } return false; }
#endif

/* ---- questions ---- */
static void ct_ask_back(ct_hold *h) { ct_sql.finalize(h->s); if (h->before >= 0) ct_db_leave(h->db); }
/* What is left after the first statement: only space and comments, or something more. */
static bool ct_more(const char *p, const char *end) {
  for (; p < end; p++) {
    if (*p == '-' && p + 1 < end && p[1] == '-') { while (p < end && *p != '\n') p++; if (p == end) break; }
    else if (*p == '/' && p + 1 < end && p[1] == '*') { p += 2; while (p + 1 < end && !(*p == '*' && p[1] == '/')) p++; p++; }
    else if (!isspace((unsigned char)*p) && *p != ';') return true;
  }
  return false;
}
#if defined(CT_USE_rt_db_start) || defined(CT_USE_rt_db_script)
static bool ct_sql_fits(ct_text sql, ct_text **e) { if (sql.len > 1000000 || memchr(sql.p, 0, (size_t)sql.len)) { *e = ct_fail(CT_T("this is too long for a question to a database, or has a zero byte in it")); return false; } return true; }
#endif
#ifdef CT_USE_rt_db_start
static ty_FI rt_db_start(int64_t id, int64_t change, int64_t wait, ct_text sql, int64_t values) {
  ty_FI r = { 0 }; bool took; if (!ct_sql_fits(sql, &r.e)) return r; ct_db *db = ct_db_enter(id, change, wait, &took, &r.e); if (!db) return r;
  void *s = NULL; const char *rest = NULL, *end = sql.p + sql.len; ct_db_no = NULL; ct_sql.mutex_enter(ct_sql.db_mutex(db->h));
  int code = ct_sql.prepare_v2(db->h, sql.p ? sql.p : "", (int)sql.len, &s, &rest); if (code) r.e = ct_sql_says(db, code, sql.p, sql.len); ct_sql.mutex_leave(ct_sql.db_mutex(db->h));
  if (!r.e && !s) r.e = ct_fail(CT_T("there is nothing to do in this question to the database"));
  if (!r.e && ct_more(rest, end)) r.e = ct_fail(CT_T("only one statement at a time; put several that belong together into `db.change`"));
  if (!r.e && ct_sql.bind_parameter_count(s) != values) r.e = ct_fail(CT_T("write values as `{value}`, without quotes around them, and not as `?` or `:name`"));
  if (r.e) { ct_sql.finalize(s); if (took) ct_db_leave(db); return r; }
  ct_hold *h = ct_take_hold(ct_ask_back, db, s); h->before = took ? (int64_t)(uint32_t)ct_sql.total_changes(db->h) : -1 - (int64_t)(uint32_t)ct_sql.total_changes(db->h); r.v = (int64_t)(intptr_t)h; return r;
}
#endif
#define CT_ASKED(st) ((ct_hold *)(intptr_t)(st))
#ifdef CT_USE_rt_db_give
/* `kind`: 0 nothing, 1 whole number, 2 fraction, 3 text, 4 bytes. */
static bool ct_is_utf8(const char *s, int64_t n) {
  const unsigned char *p = (const unsigned char *)s, *e = p + n;
  while (p < e) {
    if (*p < 0x80) { if (!*p) return false; p++; continue; }
    int k = *p >= 0xC2 && *p < 0xE0 ? 1 : *p >= 0xE0 && *p < 0xF0 ? 2 : *p >= 0xF0 && *p < 0xF5 ? 3 : 0; if (!k || e - p <= k) return false;
    if ((*p == 0xE0 && p[1] < 0xA0) || (*p == 0xED && p[1] > 0x9F) || (*p == 0xF0 && p[1] < 0x90) || (*p == 0xF4 && p[1] > 0x8F)) return false;
    for (int i = 1; i <= k; i++) if ((p[i] & 0xC0) != 0x80) return false;
    p += k + 1;
  }
  return true;
}
static ty_FN rt_db_give(int64_t st, int64_t at, int64_t kind, int64_t i, double f, ct_text t) {
  ty_FN r = { 0 }; ct_hold *h = CT_ASKED(st); int n = (int)at + 1, code;
  if (kind >= 3 && t.len > 1000000000) { r.e = ct_fail(CT_T("this is too large for one value in a database")); return r; }
  if (kind == 3 && !ct_is_utf8(t.p, t.len)) { r.e = ct_fail(CT_T("this text is not UTF-8, or has a zero byte in it; hand it over with `sql.bytes`")); return r; }
  /* Not a number has no place in a database, which would quietly make it into nothing. */
  if (kind == 2 && f != f) { r.e = ct_fail(CT_T("a database can't hold NaN")); return r; }
  switch (kind) { case 1: code = ct_sql.bind_int64(h->s, n, i); break; case 2: code = ct_sql.bind_double(h->s, n, f); break; case 3: code = ct_sql.bind_text(h->s, n, t.len ? t.p : "", (int)t.len, CT_SQL_COPY); break; case 4: code = ct_sql.bind_blob(h->s, n, t.len ? t.p : "", (int)t.len, CT_SQL_COPY); break; default: code = ct_sql.bind_null(h->s, n); }
  if (code) r.e = ct_sql_says(h->db, code, NULL, 0); return r;
}
#endif
#ifdef CT_USE_rt_db_step
static ty_FB rt_db_step(int64_t st) {
  ty_FB r = { 0 }; ct_hold *h = CT_ASKED(st); if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  void *m = ct_sql.db_mutex(h->db->h); ct_db_no = NULL; ct_sql.mutex_enter(m); ct_db_runs = true; int code = ct_sql.step(h->s); ct_db_runs = false; if (code == CT_SQL_ROW) r.v = true; else if (code != CT_SQL_DONE) r.e = ct_sql_says(h->db, code, NULL, 0); ct_sql.mutex_leave(m); return r;
}
#endif
#ifdef CT_USE_rt_db_names
static ty_LT rt_db_names(int64_t st) { ty_LT r = { 0 }; void *s = CT_ASKED(st)->s; int n = ct_sql.column_count(s); for (int i = 0; i < n; i++) { const char *c = ct_sql.column_name(s, i); if (!c) ct_trap("out of memory", 0); push_LT(&r, ct_copy_text(c, (int64_t)strlen(c))); } return r; }
#endif
#ifdef CT_USE_rt_db_kind
static int64_t rt_db_kind(int64_t st, int64_t at) { static const int kinds[] = { 0, 1, 2, 3, 4, 0 }; return kinds[ct_sql.column_type(CT_ASKED(st)->s, (int)at)]; }
#endif
#ifdef CT_USE_rt_db_int
static int64_t rt_db_int(int64_t st, int64_t at) { return ct_sql.column_int64(CT_ASKED(st)->s, (int)at); }
#endif
#ifdef CT_USE_rt_db_float
static double rt_db_float(int64_t st, int64_t at) { return ct_sql.column_double(CT_ASKED(st)->s, (int)at); }
#endif
#ifdef CT_USE_rt_db_text
static ct_text rt_db_text(int64_t st, int64_t at) {
  void *s = CT_ASKED(st)->s; const void *p = ct_sql.column_type(s, (int)at) == 3 ? (const void *)ct_sql.column_text(s, (int)at) : ct_sql.column_blob(s, (int)at); int n = ct_sql.column_bytes(s, (int)at);
  if (!p && n) ct_trap("out of memory", 0); return n ? ct_copy_text(p, n) : CT_T("");
}
#endif
#ifdef CT_USE_rt_db_done
/* How many rows it changed, or with `last` the number of the row that was added last. */
static int64_t rt_db_done(int64_t st, bool last) {
  ct_hold *h = CT_ASKED(st); uint32_t before = (uint32_t)(h->before >= 0 ? h->before : -1 - h->before);
  return last ? ct_sql.last_insert_rowid(h->db->h) : (uint32_t)ct_sql.total_changes(h->db->h) == before ? 0 : ct_sql.changes(h->db->h);
}
#endif
#ifdef CT_USE_rt_db_end
static bool rt_db_end(int64_t st) { ct_put_back(CT_ASKED(st)); return true; }
#endif
#ifdef CT_USE_rt_db_script
static ty_FN rt_db_script(int64_t id, int64_t change, int64_t wait, ct_text sql) {
  ty_FN r = { 0 }; bool took; if (!ct_sql_fits(sql, &r.e)) return r; ct_db *db = ct_db_enter(id, change, wait, &took, &r.e); if (!db) return r;
  const char *p = sql.p, *end = p + sql.len; ct_db_no = NULL; void *m = ct_sql.db_mutex(db->h); ct_sql.mutex_enter(m);
  while (p < end && !r.e) {
    void *s = NULL; const char *rest = end; int code = ct_sql.prepare_v2(db->h, p, (int)(end - p), &s, &rest);
    if (!code && s && ct_sql.bind_parameter_count(s)) r.e = ct_fail(CT_T("values can't be used here"));
    if (!code && s && !r.e) { ct_db_runs = true; while ((code = ct_sql.step(s)) == CT_SQL_ROW) { } ct_db_runs = false; if (code == CT_SQL_DONE) code = 0; }
    if (code && !r.e) r.e = ct_sql_says(db, code, p, end - p); ct_sql.finalize(s); p = rest;
  }
  ct_sql.mutex_leave(m); if (took) ct_db_leave(db); return r;
}
#endif

/* ---- changes ---- */
#ifdef CT_USE_rt_db_begin
static void ct_change_back(ct_hold *h) {
  ct_db *db = h->db; __atomic_store_n(&db->change, 0, __ATOMIC_RELEASE);
  /* Nobody may cut this short, and it can't be: undoing needs nothing that could be missing. */
  if (!ct_sql.get_autocommit(db->h)) { ct_sql.progress_handler(db->h, 0, NULL, NULL); ct_db_tell(db, "ROLLBACK"); ct_sql.progress_handler(db->h, 2000, ct_db_go_on, db); }
  ct_db_leave(db);
}
static ty_FI rt_db_begin(int64_t id, int64_t change, int64_t wait) {
  ty_FI r = { 0 }; bool took; ct_db *db = ct_db_enter(id, change, wait, &took, &r.e); if (!db) return r;
  if (db->change) { if (took) ct_db_leave(db); r.e = ct_fail(CT_T("a change can't hold another one")); return r; }
  ct_db_no = NULL; int code = ct_db_tell(db, "BEGIN IMMEDIATE"); if (code) { r.e = ct_sql_says(db, code, NULL, 0); ct_db_leave(db); return r; }
  r.v = __atomic_add_fetch(&ct_db_changes, 1, __ATOMIC_RELAXED); __atomic_store_n(&db->change, r.v, __ATOMIC_RELEASE); ct_take_hold(ct_change_back, db, NULL); return r;
}
static ct_hold *ct_change_of(int64_t id, int64_t change) { ct_db *db = ct_db_of(id); if (db && db->change == change) for (ct_hold *h = ct_holds; h; h = h->below) if (h->db == db && h->back == ct_change_back) return h; return NULL; }
#endif
#ifdef CT_USE_rt_db_commit
static ty_FN rt_db_commit(int64_t id, int64_t change) {
  ty_FN r = { 0 }; ct_hold *h = ct_change_of(id, change); if (!h) { r.e = ct_fail(CT_T("this change is over")); return r; } ct_db *db = h->db;
  if (ct_sql.get_autocommit(db->h)) r.e = ct_fail(CT_T("this change was given up after an earlier error"));
  else if (!ct_wanted()) r.e = ct_fail(CT_UNWANTED);
  else { int code = ct_db_tell(db, "COMMIT"); if (code) r.e = ct_sql_says(db, code, NULL, 0); }
  ct_put_back(h); return r;
}
#endif
#ifdef CT_USE_rt_db_undo
static bool rt_db_undo(int64_t id, int64_t change) { ct_hold *h = ct_change_of(id, change); if (h) ct_put_back(h); return h != NULL; }
#endif

#ifdef CT_USE_rt_db_copy
/* A whole and tidy copy. It gets its name only when it is complete and safely on the disk, and never replaces anything. */
static ty_FN rt_db_copy(int64_t id, int64_t change, int64_t wait, ct_text path) {
  ty_FN r = { 0 }; bool took; if (!path.len || memchr(path.p, 0, (size_t)path.len)) { r.e = ct_fail(CT_T("this is not a path")); return r; }
  ct_db *db = ct_db_enter(id, change, wait, &took, &r.e); if (!db) return r;
  if (db->change) { if (took) ct_db_leave(db); r.e = ct_fail(CT_T("a copy can't be made in the middle of a change")); return r; }
  ct_text at[3] = { path.p[0] == '/' ? CT_T("") : CT_T("./"), path, CT_T(".part") }, a = ct_cat(2, at), b = ct_cat(3, at); char *name = ct_cpath(a), *part = ct_cpath(b); drop_T(&a); drop_T(&b);
  int fd = open(name, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600), pd = -1; bool made = fd >= 0; void *s = NULL; if (made) { close(fd); pd = open(part, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600); }
  if (pd < 0) { r.e = ct_os_fail(made ? CT_T("the unfinished copy") : path); }
  else {
    close(pd); ct_db_no = NULL; bool own = ct_db_own; ct_db_own = true; int code = ct_sql.prepare_v2(db->h, "VACUUM INTO ?", -1, &s, NULL); if (!code) code = ct_sql.bind_text(s, 1, part, -1, CT_SQL_COPY); if (!code) code = ct_sql.step(s); ct_db_own = own;
    if (code != CT_SQL_DONE) r.e = ct_sql_says(db, code, NULL, 0); ct_sql.finalize(s);
    if (!r.e) {
      pd = open(part, O_RDONLY | O_CLOEXEC); char *slash = strrchr(name, '/'); char was = slash[1]; slash[1] = 0; int dir = open(name, O_RDONLY | O_DIRECTORY | O_CLOEXEC); slash[1] = was;
      if (pd < 0 || dir < 0 || fsync(pd) || rename(part, name) || fsync(dir)) r.e = ct_os_fail(path); if (pd >= 0) close(pd); if (dir >= 0) close(dir);
    }
    if (r.e) unlink(part);
  }
  if (r.e && made) unlink(name); ct_free(name); ct_free(part); if (took) ct_db_leave(db); return r;
}
#endif
#endif
