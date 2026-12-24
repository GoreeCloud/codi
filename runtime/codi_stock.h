/* Connections that are kept for the next task that needs one, for `std.postgres`. A stock has a number of places. A place is free,
   or its connection waits, or a task has it. Whoever takes a place gives it back, and if it crashes, the connection is closed. */
#ifdef __wasm__
#define CT_NO_STOCK(ret, name, args) static ret name args { ret r; memset(&r, 0, sizeof r); return r; }
#define CT_NO_STOCK_NOW(ret, name, args) static ret name args { ret r = { 0 }; r.e = ct_fail(CT_NO_NET); return r; }
#ifdef CT_USE_rt_stock_new
CT_NO_STOCK_NOW(ty_FI, rt_stock_new, (int64_t most))
#endif
#ifdef CT_USE_rt_stock_take
CT_NO_STOCK_NOW(ty_FI, rt_stock_take, (int64_t stock, int64_t wait))
#endif
#ifdef CT_USE_rt_stock_idle
CT_NO_STOCK(int64_t, rt_stock_idle, (int64_t stock))
#endif
#ifdef CT_USE_rt_stock_end
CT_NO_STOCK(bool, rt_stock_end, (int64_t stock))
#endif
#ifdef CT_USE_rt_place_line
CT_NO_STOCK(int64_t, rt_place_line, (int64_t place))
#endif
#ifdef CT_USE_rt_place_keep
CT_NO_STOCK(bool, rt_place_keep, (int64_t place, int64_t line))
#endif
#ifdef CT_USE_rt_place_give
CT_NO_STOCK(bool, rt_place_give, (int64_t place, bool good))
#endif
#ifdef CT_USE_rt_place_begin
CT_NO_STOCK(int64_t, rt_place_begin, (int64_t place))
#endif
#ifdef CT_USE_rt_place_clear
CT_NO_STOCK(int64_t, rt_place_clear, (int64_t place))
#endif
#ifdef CT_USE_rt_place_next
CT_NO_STOCK(int64_t, rt_place_next, (void))
#endif
#ifdef CT_USE_rt_place_enter
CT_NO_STOCK_NOW(ty_FN, rt_place_enter, (int64_t place, int64_t change, int64_t wait))
#endif
#ifdef CT_USE_rt_place_leave
CT_NO_STOCK(bool, rt_place_leave, (int64_t place, bool whole))
#endif
#ifdef CT_USE_rt_place_mark
CT_NO_STOCK(int64_t, rt_place_mark, (int64_t place, int64_t marks))
#endif
#ifdef CT_USE_rt_scram
CT_NO_STOCK_NOW(ty_FLT, rt_scram, (ct_text password, ct_text salt, int64_t rounds, ct_text said))
#endif
#ifdef CT_USE_rt_nonce
CT_NO_STOCK_NOW(ty_FT, rt_nonce, (int64_t count))
#endif
#else
#define CT_STOCKS 64
#define CT_PLACES 128
enum { CT_PLACE_FREE, CT_PLACE_WAITS, CT_PLACE_TAKEN };
/* `change`: the number of the change that is made on it, or 0. `marks` are set by `std.postgres`; 1 means that the connection can't be
   used any more. `busy`: a task is in the middle of a question on it. */
typedef struct { int state, busy; int64_t id, line, change, marks; } ct_place;
typedef struct { int64_t id; int most; bool made; pthread_mutex_t lock; pthread_cond_t free; ct_place p[CT_PLACES]; } ct_stock;
static ct_stock ct_stocks[CT_STOCKS]; static pthread_mutex_t ct_stock_lock = PTHREAD_MUTEX_INITIALIZER; static int64_t ct_stock_count;
#define CT_STOCK_BROKEN 1

static ct_stock *ct_stock_of(int64_t id) { ct_stock *s = &ct_stocks[(uint64_t)id % CT_STOCKS]; return id > 0 && __atomic_load_n(&s->id, __ATOMIC_ACQUIRE) == id ? s : NULL; }
/* The number of a place says where it is, and changes every time that somebody takes it. */
static ct_place *ct_place_of(int64_t id, ct_stock **in) {
  if (id <= 0) return NULL; ct_stock *s = &ct_stocks[id % CT_STOCKS]; ct_place *p = &s->p[id / CT_STOCKS % CT_PLACES]; *in = s; return __atomic_load_n(&p->id, __ATOMIC_ACQUIRE) == id ? p : NULL;
}
/* From one task to another. A connection in the stock belongs to nobody. */
static void ct_adopt(int64_t line) { ct_sock *s = ct_sock_of(line); if (s) { s->below = ct_opened; ct_opened = (int)(line % CT_SOCKS) + 1; } }
static void ct_disown(int64_t line) { int fd = (int)(line % CT_SOCKS); for (int *p = &ct_opened; *p; p = &ct_socks[*p - 1].below) if (*p - 1 == fd) { *p = ct_socks[fd].below; ct_socks[fd].below = 0; return; } }
static void ct_hang_up(int64_t line) { if (!ct_sock_of(line)) return; ct_disown(line); int before = ct_opened; ct_adopt(line); ct_shut((int)(line % CT_SOCKS)); ct_opened = before; }
static void ct_stock_wait(ct_stock *s) { struct timespec t; clock_gettime(CT_BELL_CLOCK, &t); t.tv_nsec += 10000000; if (t.tv_nsec >= 1000000000) { t.tv_nsec -= 1000000000; t.tv_sec++; } pthread_cond_timedwait(&s->free, &s->lock, &t); }
/* While it waits, the other side has nothing to say. If it did, or hung up, the connection is of no use. */
static bool ct_is_quiet(int64_t line) { ct_sock *s = ct_sock_of(line); if (!s || s->len) return false; struct pollfd p = { (int)(line % CT_SOCKS), POLLIN, 0 }; int n; do n = poll(&p, 1, 0); while (n < 0 && errno == EINTR); return !n; }

static void ct_stock_back(ct_hold *h) {
  ct_stock *s = h->on; pthread_mutex_lock(&s->lock); __atomic_store_n(&s->id, 0, __ATOMIC_RELEASE);
  for (int i = 0; i < s->most; i++) if (s->p[i].state == CT_PLACE_WAITS) { ct_hang_up(s->p[i].line); s->p[i].state = CT_PLACE_FREE; }
  pthread_mutex_unlock(&s->lock); pthread_mutex_lock(&ct_stock_lock); s->most = 0; pthread_mutex_unlock(&ct_stock_lock);
}
#ifdef CT_USE_rt_stock_new
static ty_FI rt_stock_new(int64_t most) {
  ty_FI r = { 0 }; ct_stock *s = NULL; pthread_mutex_lock(&ct_stock_lock);
  for (int i = 0; i < CT_STOCKS && !s; i++) if (!ct_stocks[i].most) { s = &ct_stocks[i]; s->most = (int)most; if (!s->made) { pthread_mutex_init(&s->lock, NULL); ct_new_bell(&s->free); s->made = true; } r.v = ++ct_stock_count * CT_STOCKS + i; __atomic_store_n(&s->id, r.v, __ATOMIC_RELEASE); }
  pthread_mutex_unlock(&ct_stock_lock); if (s) ct_take_hold(ct_stock_back, s, NULL); else r.e = ct_fail(CT_T("this program has too many databases open")); return r;
}
#endif
#ifdef CT_USE_rt_stock_end
static bool rt_stock_end(int64_t stock) { ct_stock *s = ct_stock_of(stock); for (ct_hold *h = ct_holds; s && h; h = h->below) if (h->on == s && h->back == ct_stock_back) { ct_put_back(h); return true; } return false; }
#endif
/* A place goes back. `n` is 1 if the connection may be used again. */
static void ct_place_back(ct_hold *h) {
  ct_stock *s = h->on; ct_place *p = h->with; bool keep = h->n && !(p->marks & CT_STOCK_BROKEN) && ct_sock_of(p->line); int64_t line = p->line;
  if (keep) ct_disown(line); else { ct_hang_up(line); line = 0; }
  pthread_mutex_lock(&s->lock); __atomic_store_n(&p->id, 0, __ATOMIC_RELEASE); p->line = line; p->change = p->marks = p->busy = 0; p->state = keep ? CT_PLACE_WAITS : CT_PLACE_FREE; pthread_cond_signal(&s->free); pthread_mutex_unlock(&s->lock);
}
#ifdef CT_USE_rt_stock_take
/* Waits for a place. If its line is 0, there is no connection yet, and whoever has the place makes one. */
static ty_FI rt_stock_take(int64_t stock, int64_t wait) {
  ty_FI r = { 0 }; ct_stock *s = ct_stock_of(stock); if (!s) { r.e = ct_fail(CT_T("this database is closed")); return r; } int64_t start = ct_clock();
  for (;;) {
    ct_place *p = NULL; if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; } pthread_mutex_lock(&s->lock);
    for (int i = 0; i < s->most && !p; i++) if (s->p[i].state == CT_PLACE_WAITS) p = &s->p[i];
    for (int i = 0; i < s->most && !p; i++) if (s->p[i].state == CT_PLACE_FREE) p = &s->p[i];
    if (p) {
      int64_t line = p->state == CT_PLACE_WAITS ? p->line : 0; p->state = CT_PLACE_TAKEN; p->line = 0; p->change = p->marks = p->busy = 0;
      r.v = (__atomic_add_fetch(&ct_stock_count, 1, __ATOMIC_RELAXED) * CT_PLACES + (p - s->p)) * CT_STOCKS + (s - ct_stocks); __atomic_store_n(&p->id, r.v, __ATOMIC_RELEASE); pthread_mutex_unlock(&s->lock); ct_take_hold(ct_place_back, s, p);
      if (line && ct_is_quiet(line)) { ct_adopt(line); p->line = line; } else if (line) ct_hang_up(line);
      return r;
    }
    if (ct_clock() - start >= wait) { pthread_mutex_unlock(&s->lock); r.e = ct_fail(CT_T("the database is busy: all connections to it have been in use for too long")); return r; }
    ct_stock_wait(s); pthread_mutex_unlock(&s->lock);
  }
}
#endif
#ifdef CT_USE_rt_stock_idle
/* One connection that waits, to say goodbye on it, or 0. It belongs to this task now. */
static int64_t rt_stock_idle(int64_t stock) {
  ct_stock *s = ct_stock_of(stock); int64_t line = 0; if (!s) return 0; pthread_mutex_lock(&s->lock); for (int i = 0; i < s->most && !line; i++) if (s->p[i].state == CT_PLACE_WAITS) { line = s->p[i].line; s->p[i].state = CT_PLACE_FREE; s->p[i].line = 0; }
  pthread_mutex_unlock(&s->lock); if (line) ct_adopt(line); return line;
}
#endif
#ifdef CT_USE_rt_place_line
static int64_t rt_place_line(int64_t place) { ct_stock *s; ct_place *p = ct_place_of(place, &s); return p ? p->line : 0; }
#endif
#ifdef CT_USE_rt_place_keep
/* The connection that was made for it. If the other side disappears without a word, that is noticed within two minutes. */
static bool rt_place_keep(int64_t place, int64_t line) {
  ct_stock *s; ct_place *p = ct_place_of(place, &s); if (!p) return false; p->line = line; int fd = (int)(line % CT_SOCKS), on = 1; setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &on, sizeof on);
#ifdef TCP_KEEPIDLE
  int idle = 60, again = 15, times = 4; setsockopt(fd, IPPROTO_TCP, TCP_KEEPIDLE, &idle, sizeof idle); setsockopt(fd, IPPROTO_TCP, TCP_KEEPINTVL, &again, sizeof again); setsockopt(fd, IPPROTO_TCP, TCP_KEEPCNT, &times, sizeof times);
#endif
  return true;
}
#endif
#ifdef CT_USE_rt_place_give
static bool rt_place_give(int64_t place, bool good) { ct_stock *s; ct_place *p = ct_place_of(place, &s); for (ct_hold *h = ct_holds; p && h; h = h->below) if (h->with == p && h->back == ct_place_back) { h->n = good; ct_put_back(h); return true; } return false; }
#endif
#ifdef CT_USE_rt_place_begin
/* Marks it as being in the middle of a change, or with a second call as not being in one any more. */
static int64_t rt_place_begin(int64_t place) { ct_stock *s; ct_place *p = ct_place_of(place, &s); if (!p) return 0; int64_t n = p->change ? 0 : __atomic_add_fetch(&ct_stock_count, 1, __ATOMIC_RELAXED); __atomic_store_n(&p->change, n, __ATOMIC_RELEASE); return n; }
#endif
#ifdef CT_USE_rt_place_mark
/* Sets marks, and gives all that are set. */
static int64_t rt_place_mark(int64_t place, int64_t marks) { ct_stock *s; ct_place *p = ct_place_of(place, &s); return p ? __atomic_or_fetch(&p->marks, marks, __ATOMIC_ACQ_REL) : CT_STOCK_BROKEN; }
#endif
#ifdef CT_USE_rt_place_clear
/* Takes all marks away, and gives what they were. */
static int64_t rt_place_clear(int64_t place) { ct_stock *s; ct_place *p = ct_place_of(place, &s); return p ? __atomic_exchange_n(&p->marks, 0, __ATOMIC_ACQ_REL) : 0; }
#endif
#ifdef CT_USE_rt_place_next
/* A number that nobody has had before. */
static int64_t rt_place_next(void) { return __atomic_add_fetch(&ct_stock_count, 1, __ATOMIC_RELAXED); }
#endif
/* One question at a time. If it is left in the middle, nobody can tell what comes next on the connection, so it is broken. */
#ifdef CT_USE_rt_place_enter
static void ct_enter_back(ct_hold *h) { ct_stock *s = h->on; ct_place *p = h->with; pthread_mutex_lock(&s->lock); if (!h->n) __atomic_or_fetch(&p->marks, CT_STOCK_BROKEN, __ATOMIC_ACQ_REL); p->busy = 0; pthread_cond_broadcast(&s->free); pthread_mutex_unlock(&s->lock); }
static ty_FN rt_place_enter(int64_t place, int64_t change, int64_t wait) {
  ty_FN r = { 0 }; ct_stock *s; ct_place *p = ct_place_of(place, &s); if (!p) { r.e = ct_fail(CT_T("this change is over")); return r; } int64_t start = ct_clock(); pthread_mutex_lock(&s->lock);
  for (;;) {
    /* Again after every wait, because the change can end while this task waits for its turn. */
    if (ct_place_of(place, &s) != p || __atomic_load_n(&p->change, __ATOMIC_ACQUIRE) != change) { pthread_mutex_unlock(&s->lock); r.e = ct_fail(CT_T("this change is over")); return r; }
    if (!p->busy) break;
    bool wanted = ct_wanted(); if (!wanted || ct_clock() - start >= wait) { pthread_mutex_unlock(&s->lock); r.e = ct_fail(wanted ? CT_T("the database is busy: another task has used this change for too long") : CT_UNWANTED); return r; }
    ct_stock_wait(s);
  }
  p->busy = 1; pthread_mutex_unlock(&s->lock); ct_take_hold(ct_enter_back, s, p); return r;
}
#endif
#ifdef CT_USE_rt_place_leave
static bool rt_place_leave(int64_t place, bool whole) { ct_stock *s; ct_place *p = ct_place_of(place, &s); for (ct_hold *h = ct_holds; p && h; h = h->below) if (h->with == p && h->back == ct_enter_back) { h->n = whole; ct_put_back(h); return true; } return false; }
#endif

#ifdef CT_USE_rt_nonce
static ty_FT rt_nonce(int64_t count) { ty_FT r = { 0 }; if ((r.e = ct_ssl_ready())) return r; unsigned char b[64]; int n = (int)(count < 0 || count > 64 ? 64 : count);
#ifdef CT_JAVA_TLS
  ct_text p = { (char *)memset(b, 0, 64), n, 0 }; ct_said s = ct_java_call(NULL, 'r', 1, &p, NULL); if (s.status == CT_SAID_DONE && s.rest_len == n) r.v = ct_copy_text(s.rest, n); else r.e = ct_fail(CT_T("the system gives no random numbers")); free(s.all); return r;
#else
  if (ct_ssl.RAND_bytes(b, n) != 1) r.e = ct_fail(CT_T("the system gives no random numbers")); else r.v = ct_copy_text((char *)b, n); return r;
#endif
}
#endif
#ifdef CT_USE_rt_scram
/* What SCRAM-SHA-256 (RFC 7677) needs of the password: the proof that this side knows it, and what the other side has to say to show
   that it does too. All of the cryptography is OpenSSL's. */
static ty_FLT rt_scram(ct_text password, ct_text salt, int64_t rounds, ct_text said) {
  ty_FLT r = { 0 }; if ((r.e = ct_ssl_ready())) return r;
#ifdef CT_JAVA_TLS
  unsigned char n4[4] = { (unsigned char)(rounds >> 24), (unsigned char)(rounds >> 16), (unsigned char)(rounds >> 8), (unsigned char)rounds }; ct_text p[4] = { password, salt, { (char *)n4, 4, 0 }, said }; ct_said s = ct_java_call(NULL, 's', 4, p, NULL);
  if (s.status == CT_SAID_DONE && s.rest_len == 64) { push_LT(&r.v, ct_copy_text(s.rest, 32)); push_LT(&r.v, ct_copy_text(s.rest + 32, 32)); } else { ct_java_note(&s); r.e = ct_two("the password can't be used: ", ct_ssl_why("this system did not say why")); ct_ssl_forget(); }
  if (s.all) memset(s.all, 0, (size_t)(s.rest_len + 5)); free(s.all); return r;
#else
  unsigned char salted[32], key[32], stored[32], sign[32], proof[32]; unsigned n = 0; const void *sha = ct_ssl.EVP_sha256();
  bool ok = password.len < 65536 && salt.len < 65536 && ct_ssl.PKCS5_PBKDF2_HMAC(password.len ? password.p : "", (int)password.len, (const unsigned char *)salt.p, (int)salt.len, (int)rounds, sha, 32, salted) == 1
    && ct_ssl.HMAC(sha, salted, 32, (const unsigned char *)"Client Key", 10, key, &n) && ct_ssl.EVP_Digest(key, 32, stored, &n, sha, NULL) == 1 && ct_ssl.HMAC(sha, stored, 32, (const unsigned char *)said.p, (size_t)said.len, sign, &n);
  if (ok) for (int i = 0; i < 32; i++) proof[i] = key[i] ^ sign[i];
  ok = ok && ct_ssl.HMAC(sha, salted, 32, (const unsigned char *)"Server Key", 10, key, &n) && ct_ssl.HMAC(sha, key, 32, (const unsigned char *)said.p, (size_t)said.len, sign, &n);
  if (ok) { push_LT(&r.v, ct_copy_text((char *)proof, 32)); push_LT(&r.v, ct_copy_text((char *)sign, 32)); } else r.e = ct_two("the password can't be used: ", ct_ssl_why("OpenSSL did not say why"));
  ct_ssl.OPENSSL_cleanse(salted, 32); ct_ssl.OPENSSL_cleanse(key, 32); ct_ssl.OPENSSL_cleanse(stored, 32); return r;
#endif
}
#endif
#endif
