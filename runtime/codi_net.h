/* Connections, for programs that use `std.net`. Codi code holds a number that says which one it means. A number is never used
   twice, so one that is kept too long finds nothing, instead of somebody else's connection. Every wait ends when the result
   is no longer needed, or when a limit on time has passed. */
#define CT_CLOSED CT_T("this connection is closed")
/* `codi_local.h` waits and stops in the same way. */
#if defined(CT_USE_rt_local_accept) && !defined(CT_USE_rt_accept)
#define CT_USE_rt_accept
#endif
#if defined(CT_USE_rt_local_watch) && !defined(CT_USE_rt_watch)
#define CT_USE_rt_watch
#endif
#ifdef __wasm__
#define CT_NO_NET CT_T("connections are not available on the web target")
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#ifdef CT_USE_rt_nearby
#include <ifaddrs.h>
#include <net/if.h>
#endif
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
/* The C library only names this one for programs that ask for all of its extensions. Without a name, new compilers refuse it. */
#if defined(__linux__) && !defined(__ANDROID__) && !defined(_GNU_SOURCE)
extern int accept4(int fd, struct sockaddr *who, socklen_t *size, int flags);
#endif
#define CT_SOCKS 16384
#define CT_PIECE 65536
/* `below`: the one that this task opened before, plus one. `busy`: who is reading (1) and sending (2) at the moment. */
struct ct_tls; static void ct_tls_free(struct ct_tls *t); static void ct_ctx_free(void *ctx); struct ct_show; static void ct_show_drop(struct ct_show *w);
/* `tls`: the encryption, if it has one. `show`: for a listener, the certificates that it shows, and `next` those that it is given. `file`: for a listener on this computer, the file that others
   find it by, and `lock`, which says that the file is in use. */
typedef struct { int64_t id; int below, busy; char *held; int64_t at, len, cap; struct ct_tls *tls; struct ct_show *show, *next; char *file; int lock; } ct_sock;
static ct_sock ct_socks[CT_SOCKS]; static int64_t ct_serial;

static void ct_quiet(int fd) {
  fcntl(fd, F_SETFD, FD_CLOEXEC); fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK); int on = 1; (void)on;
#ifdef SO_NOSIGPIPE
  setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif
}
static int ct_socket_of(int family, int kind) {
#ifdef SOCK_CLOEXEC
  int fd = socket(family, kind | SOCK_CLOEXEC, 0);
#else
  int fd = socket(family, kind, 0);
#endif
  if (fd >= CT_SOCKS) { close(fd); errno = EMFILE; return -1; }
  if (fd >= 0) ct_quiet(fd);
  return fd;
}
static int ct_socket(int family) { return ct_socket_of(family, SOCK_STREAM); }
/* From here on it belongs to the task that runs, and is closed at the latest when that ends. */
static int64_t ct_open(int fd) {
  int64_t id = __atomic_add_fetch(&ct_serial, 1, __ATOMIC_RELAXED) * CT_SOCKS + fd; ct_sock *s = &ct_socks[fd];
  /* Whoever had this place before is done with it. */
  (void)__atomic_load_n(&s->id, __ATOMIC_ACQUIRE); s->below = ct_opened; s->busy = 0; s->held = NULL; s->at = s->len = s->cap = 0; s->tls = NULL; s->show = s->next = NULL; s->file = NULL; __atomic_store_n(&s->id, id, __ATOMIC_RELEASE); ct_opened = fd + 1; return id;
}
/* The place of a connection, or NULL if it is closed. */
static ct_sock *ct_sock_of(int64_t id) { ct_sock *s = id > 0 ? &ct_socks[id % CT_SOCKS] : NULL; return s && __atomic_load_n(&s->id, __ATOMIC_ACQUIRE) == id ? s : NULL; }
static void ct_shut(int fd) { ct_sock *s = &ct_socks[fd]; ct_opened = s->below; char *held = s->held; struct ct_tls *tls = s->tls; struct ct_show *show = s->show, *next = s->next; char *file = s->file; int lock = s->lock; s->held = NULL; s->tls = NULL; s->show = s->next = NULL; s->file = NULL; __atomic_store_n(&s->id, 0, __ATOMIC_RELEASE); ct_tls_free(tls); ct_show_drop(show); ct_show_drop(next); if (file) unlink(file); close(fd); if (file) { close(lock); free(file); } ct_free(held); }
static void ct_close_down_to(int mark) { while (ct_opened != mark && ct_opened) ct_shut(ct_opened - 1); }

static ct_rope *ct_hold_rope(void) {
  pthread_once(&ct_bell_once, ct_bell_make); pthread_mutex_lock(&ct_bell_lock);
  if (!ct_rope_now) { int p[2]; ct_rope *r = malloc(sizeof *r); if (r && pipe(p)) { free(r); r = NULL; } if (r) { ct_quiet(p[0]); ct_quiet(p[1]); *r = (ct_rope){ p[0], p[1], 0 }; ct_rope_now = r; } }
  ct_rope *r = ct_rope_now; if (r) r->users++; pthread_mutex_unlock(&ct_bell_lock); return r;
}
static void ct_let_go(ct_rope *r) {
  if (!r) return;
  pthread_mutex_lock(&ct_bell_lock); bool last = !--r->users && r != ct_rope_now; pthread_mutex_unlock(&ct_bell_lock); if (last) { close(r->in); close(r->out); free(r); }
}
/* Waits until there is something to do for `fd`, or for `also` if that is not -1. */
enum { CT_READY, CT_ALSO, CT_LATE, CT_NOT_WANTED };
static int ct_net_wait(int fd, short what, int also, int64_t until) {
  fflush(stdout); ct_rope *w = ct_hold_rope(); int r;
  for (;;) {
    if (!ct_wanted()) { r = CT_NOT_WANTED; break; }
    int64_t now = ct_clock(), next = until ? until : INT64_MAX; if (until && now >= until) { r = CT_LATE; break; }
    for (ct_group *g = ct_in; g; g = g->up) if (g->until && g->until < next) next = g->until;
    int64_t ms = next == INT64_MAX ? -1 : next - now; if (ms > 3600000) ms = 3600000; if (ms < 0 && ms != -1) ms = 0; /* Without a pipe it has to look now and then. */ if (!w && (ms < 0 || ms > 50)) ms = 50;
    struct pollfd p[3] = { { fd, what, 0 }, { also, POLLIN, 0 }, { w ? w->in : -1, POLLIN, 0 } }; int n = poll(p, 3, (int)ms);
    if (n < 0 && errno != EINTR && errno != EAGAIN) ct_trap("the system can't wait for a connection", 0);
    if (n > 0 && p[1].revents) { r = CT_ALSO; break; }
    if (n > 0 && p[0].revents) { r = CT_READY; break; }
    if (!w || (n > 0 && p[2].revents)) { ct_let_go(w); w = ct_hold_rope(); }
  }
  ct_let_go(w); return r;
}

#include <arpa/inet.h>
#if defined(__ANDROID__) && !defined(CT_JAVA_TLS)
#define CT_JAVA_TLS
#endif
#ifdef CT_JAVA_TLS
#include "codi_java.h"
#else
/* Encryption comes from the system's own OpenSSL 3, so a repair there reaches every program without building it again. It is
   opened when it is first needed, and programs that never need it work without it. `tests/net/openssl.c` compares the numbers
   below with OpenSSL's own. */
#include <dlfcn.h>
#define CT_SSL_LIST(X) \
  X(void *, TLS_client_method, (void)) X(void *, TLS_server_method, (void)) X(void *, SSL_CTX_new, (void *)) X(void, SSL_CTX_free, (void *)) X(long, SSL_CTX_ctrl, (void *, int, long, void *)) \
  X(void, SSL_CTX_set_security_level, (void *, int)) X(int, SSL_CTX_set_cipher_list, (void *, const char *)) X(uint64_t, SSL_CTX_set_options, (void *, uint64_t)) X(int, SSL_CTX_set_num_tickets, (void *, size_t)) \
  X(void, SSL_CTX_set_verify, (void *, int, void *)) X(int, SSL_CTX_set_default_verify_paths, (void *)) X(void *, SSL_CTX_get_cert_store, (const void *)) X(int, SSL_CTX_use_certificate, (void *, void *)) \
  X(int, SSL_CTX_use_PrivateKey, (void *, void *)) X(int, SSL_CTX_check_private_key, (const void *)) X(void *, SSL_CTX_get0_certificate, (const void *)) X(long, SSL_CTX_callback_ctrl, (void *, int, void (*)(void))) \
  X(const char *, SSL_get_servername, (const void *, int)) X(void *, SSL_set_SSL_CTX, (void *, void *)) X(void *, SSL_new, (void *)) X(void, SSL_free, (void *)) X(void, SSL_set_bio, (void *, void *, void *)) \
  X(long, SSL_ctrl, (void *, int, long, void *)) X(int, SSL_set1_host, (void *, const char *)) X(void, SSL_set_hostflags, (void *, unsigned)) X(void *, SSL_get0_param, (void *)) X(int, SSL_connect, (void *)) \
  X(int, SSL_accept, (void *)) X(int, SSL_read, (void *, void *, int)) X(int, SSL_write, (void *, const void *, int)) X(int, SSL_pending, (const void *)) X(int, SSL_shutdown, (void *)) X(int, SSL_get_error, (const void *, int)) X(long, SSL_get_verify_result, (const void *))
#define CT_CRYPTO_LIST(X) \
  X(void *, BIO_meth_new, (int, const char *)) X(int, BIO_meth_set_read, (void *, int (*)(void *, char *, int))) X(int, BIO_meth_set_write, (void *, int (*)(void *, const char *, int))) \
  X(int, BIO_meth_set_ctrl, (void *, long (*)(void *, int, long, void *))) X(void *, BIO_new, (const void *)) X(void, BIO_set_data, (void *, void *)) X(void *, BIO_get_data, (void *)) X(void, BIO_set_init, (void *, int)) \
  X(void, BIO_set_flags, (void *, int)) X(void, BIO_clear_flags, (void *, int)) X(void *, BIO_new_mem_buf, (const void *, int)) X(int, BIO_free, (void *)) \
  X(void *, PEM_read_bio_X509, (void *, void **, int (*)(char *, int, int, void *), void *)) X(void *, PEM_read_bio_PrivateKey, (void *, void **, int (*)(char *, int, int, void *), void *)) \
  X(int, RAND_bytes, (unsigned char *, int)) X(const void *, EVP_sha256, (void)) X(int, EVP_Digest, (const void *, size_t, unsigned char *, unsigned *, const void *, void *)) \
  X(unsigned char *, HMAC, (const void *, const void *, int, const unsigned char *, size_t, unsigned char *, unsigned *)) X(int, PKCS5_PBKDF2_HMAC, (const char *, int, const unsigned char *, int, int, const void *, int, unsigned char *)) X(void, OPENSSL_cleanse, (void *, size_t)) \
  X(void, X509_free, (void *)) X(int, X509_check_host, (void *, const char *, size_t, unsigned, char **)) X(void, EVP_PKEY_free, (void *)) X(int, X509_STORE_add_cert, (void *, void *)) X(int, X509_STORE_set_flags, (void *, unsigned long)) X(int, X509_VERIFY_PARAM_set1_ip_asc, (void *, const char *)) \
  X(const char *, X509_verify_cert_error_string, (long)) X(void, ERR_clear_error, (void)) X(unsigned long, ERR_get_error, (void)) X(const char *, ERR_reason_error_string, (unsigned long))
#define CT_ONE(ret, name, args) ret (*name) args;
static struct { CT_SSL_LIST(CT_ONE) CT_CRYPTO_LIST(CT_ONE) } ct_ssl;
#undef CT_ONE
enum { CT_TLS_1_2 = 0x0303, CT_SET_ASKED = 53, CT_SET_ASKED_WITH = 54, CT_SET_MODE = 33, CT_SET_CACHE = 44, CT_SET_NAME = 55, CT_ADD_CHAIN = 89, CT_SET_LEAST = 123, CT_MODES = 1 | 2 | 16, CT_VERIFY_PEER = 1, CT_NO_PARTIAL_WILDCARDS = 4, CT_NEVER_SUBJECT = 32,
  CT_PARTIAL_CHAIN = 0x80000, CT_WANT_READ = 2, CT_WANT_WRITE = 3, CT_SYSTEM = 5, CT_ENDED = 6, CT_BIO_READ = 1, CT_BIO_WRITE = 2, CT_BIO_RETRY = 8, CT_BIO_FLUSH = 11, CT_BIO_SOURCE = 0x400 };
#define CT_NO_TICKET ((uint64_t)1 << 14)
#define CT_NO_COMPRESSION ((uint64_t)1 << 17)
#define CT_NO_RENEGOTIATION ((uint64_t)1 << 30)
struct ct_tls { void *ssl; pthread_mutex_t lock; int fd; bool broken, cut; };

/* OpenSSL reads and writes through these, because its own way would let a lost connection stop the whole program. */
static int ct_bio_read(void *b, char *to, int room) {
  struct ct_tls *t = ct_ssl.BIO_get_data(b); ssize_t n; do n = recv(t->fd, to, (size_t)room, 0); while (n < 0 && errno == EINTR);
  ct_ssl.BIO_clear_flags(b, CT_BIO_READ | CT_BIO_WRITE | CT_BIO_RETRY); if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) ct_ssl.BIO_set_flags(b, CT_BIO_READ | CT_BIO_RETRY); if (!n) t->cut = true; return (int)n;
}
static int ct_bio_write(void *b, const char *from, int len) {
  struct ct_tls *t = ct_ssl.BIO_get_data(b); ssize_t n; do n = send(t->fd, from, (size_t)len, MSG_NOSIGNAL); while (n < 0 && errno == EINTR);
  ct_ssl.BIO_clear_flags(b, CT_BIO_READ | CT_BIO_WRITE | CT_BIO_RETRY); if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) ct_ssl.BIO_set_flags(b, CT_BIO_WRITE | CT_BIO_RETRY); return (int)n;
}
static long ct_bio_ctrl(void *b, int what, long n, void *p) { (void)b; (void)n; (void)p; return what == CT_BIO_FLUSH; }
static int ct_no_password(char *to, int room, int writing, void *p) { (void)to; (void)room; (void)writing; (void)p; return -1; }

static pthread_once_t ct_ssl_once = PTHREAD_ONCE_INIT; static bool ct_ssl_there; static void *ct_ssl_bio, *ct_ssl_system;
/* What every use of encryption has in common: nothing older than TLS 1.2, and only ways that keep old conversations closed
   when a key gets lost later. Nothing is remembered between connections. */
static void *ct_ssl_new(bool serves) {
  void *c = ct_ssl.SSL_CTX_new(serves ? ct_ssl.TLS_server_method() : ct_ssl.TLS_client_method()); if (!c) return NULL;
  ct_ssl.SSL_CTX_set_security_level(c, 2); ct_ssl.SSL_CTX_set_options(c, CT_NO_TICKET | CT_NO_COMPRESSION | CT_NO_RENEGOTIATION); ct_ssl.SSL_CTX_ctrl(c, CT_SET_MODE, CT_MODES, NULL); ct_ssl.SSL_CTX_ctrl(c, CT_SET_CACHE, 0, NULL);
  if (ct_ssl.SSL_CTX_ctrl(c, CT_SET_LEAST, CT_TLS_1_2, NULL) == 1 && ct_ssl.SSL_CTX_set_cipher_list(c, "ECDHE+AESGCM:ECDHE+CHACHA20") == 1 && ct_ssl.SSL_CTX_set_num_tickets(c, 0) == 1) { if (!serves) ct_ssl.SSL_CTX_set_verify(c, CT_VERIFY_PEER, NULL); return c; }
  ct_ssl.SSL_CTX_free(c); return NULL;
}
static void ct_ssl_open(void) {
  void *s = dlopen("libssl.so.3", RTLD_NOW | RTLD_LOCAL), *c = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL); if (!s || !c) return;
#define CT_ONE(ret, name, args) if (!(*(void **)&ct_ssl.name = dlsym(from, #name))) return;
  { void *from = s; CT_SSL_LIST(CT_ONE) } { void *from = c; CT_CRYPTO_LIST(CT_ONE) }
#undef CT_ONE
  ct_ssl_bio = ct_ssl.BIO_meth_new(127 | CT_BIO_SOURCE, "codi"); if (!ct_ssl_bio) return;
  ct_ssl.BIO_meth_set_read(ct_ssl_bio, ct_bio_read); ct_ssl.BIO_meth_set_write(ct_ssl_bio, ct_bio_write); ct_ssl.BIO_meth_set_ctrl(ct_ssl_bio, ct_bio_ctrl);
  ct_ssl_system = ct_ssl_new(false); ct_ssl_there = ct_ssl_system && ct_ssl.SSL_CTX_set_default_verify_paths(ct_ssl_system) == 1; ct_ssl.ERR_clear_error();
}
static ct_text *ct_ssl_ready(void) { pthread_once(&ct_ssl_once, ct_ssl_open); return ct_ssl_there ? NULL : ct_fail(CT_T("this system has no OpenSSL 3, which encrypted connections need")); }
/* What OpenSSL says went wrong first. */
static const char *ct_ssl_why(const char *otherwise) { unsigned long e = ct_ssl.ERR_get_error(); const char *w = e ? ct_ssl.ERR_reason_error_string(e) : NULL; ct_ssl.ERR_clear_error(); return e >> 23 == 20 && (e & 0x7fffff) == 267 ? "what comes back is not encrypted" : w ? w : otherwise; }
static void ct_ssl_forget(void) { ct_ssl.ERR_clear_error(); }
static const char *ct_ssl_other(long e) { return ct_ssl.X509_verify_cert_error_string(e); }
static ct_text *ct_two(const char *a, const char *b) { ct_text p[2] = { { a, (int64_t)strlen(a), 0 }, { b, (int64_t)strlen(b), 0 } }; return ct_fail(ct_cat(2, p)); }

/* Gives a connection its encryption, and lets both sides agree on it. */
static void ct_tls_free(struct ct_tls *t) { if (!t) return; ct_ssl.SSL_free(t->ssl); ct_ssl.ERR_clear_error(); pthread_mutex_destroy(&t->lock); free(t); }
static struct ct_tls *ct_tls_new(int fd, void *ctx) {
  struct ct_tls *t = calloc(1, sizeof *t); void *b = NULL; if (!t) return NULL; t->fd = fd; pthread_mutex_init(&t->lock, NULL); t->ssl = ct_ssl.SSL_new(ctx);
  if (t->ssl) b = ct_ssl.BIO_new(ct_ssl_bio); if (!b) { ct_tls_free(t); return NULL; }
  ct_ssl.BIO_set_data(b, t); ct_ssl.BIO_set_init(b, 1); ct_ssl.SSL_set_bio(t->ssl, b, b); return t;
}
/* 1 when it is done, 0 if it failed, and -2 if it is not wanted any more. */
static int ct_tls_agree(struct ct_tls *t, bool serves) {
  for (;;) {
    if (!ct_wanted()) return -2;
    ct_ssl.ERR_clear_error(); int r = serves ? ct_ssl.SSL_accept(t->ssl) : ct_ssl.SSL_connect(t->ssl); if (r == 1) return 1;
    int e = ct_ssl.SSL_get_error(t->ssl, r); if (e != CT_WANT_READ && e != CT_WANT_WRITE) { t->broken = true; return 0; }
    if (ct_net_wait(t->fd, e == CT_WANT_READ ? POLLIN : POLLOUT, -1, 0) == CT_NOT_WANTED) return -2;
  }
}
/* Reads or writes a piece. Gives how much, 0 at a proper end, -1 for a lost connection, -2 if it is not wanted, -3 if the
   other side is gone without having said that this was all, and -4 if the encryption does not fit. */
static int64_t ct_tls_move(struct ct_tls *t, char *to, const char *from, int64_t len) {
  if (len > 1 << 20) len = 1 << 20;
  for (;;) {
    if (!ct_wanted()) return -2;
    pthread_mutex_lock(&t->lock); if (t->broken) { pthread_mutex_unlock(&t->lock); return -3; }
    ct_ssl.ERR_clear_error(); errno = 0; int n = to ? ct_ssl.SSL_read(t->ssl, to, (int)len) : ct_ssl.SSL_write(t->ssl, from, (int)len), lost = errno, e = n > 0 ? 0 : ct_ssl.SSL_get_error(t->ssl, n); if (e == 1 || e == CT_SYSTEM) t->broken = true;
    bool cut = t->cut; pthread_mutex_unlock(&t->lock);
    if (n > 0) return n; if (e == CT_ENDED) return 0;
    if (e != CT_WANT_READ && e != CT_WANT_WRITE) { errno = lost; return cut ? -3 : e == CT_SYSTEM && lost ? -1 : -4; }
    if (ct_net_wait(t->fd, e == CT_WANT_READ ? POLLIN : POLLOUT, -1, 0) == CT_NOT_WANTED) return -2;
  }
}
/* Whether reading gives something without waiting for the other side: what was opened already, or the end. */
static bool ct_tls_held(struct ct_tls *t) { pthread_mutex_lock(&t->lock); bool b = t->broken || ct_ssl.SSL_pending(t->ssl) > 0; pthread_mutex_unlock(&t->lock); return b; }
/* Tells the other side that this was all. */
static void ct_tls_end(struct ct_tls *t, int64_t until) {
  for (;;) {
    pthread_mutex_lock(&t->lock); int r = 1, e = 0; if (!t->broken) { ct_ssl.ERR_clear_error(); r = ct_ssl.SSL_shutdown(t->ssl); e = r < 0 ? ct_ssl.SSL_get_error(t->ssl, r) : 0; } pthread_mutex_unlock(&t->lock);
    if (e != CT_WANT_WRITE || ct_net_wait(t->fd, POLLOUT, -1, until) != CT_READY) return;
  }
}
/* All certificates in a text, handed to `use` one by one. Gives how many, or -1. */
static int ct_certificates(ct_text pem, int (*use)(void *ctx, void *cert, int i), void *ctx) {
  if (pem.len > 1 << 24) return -1; void *b = ct_ssl.BIO_new_mem_buf(pem.len ? pem.p : "", (int)pem.len), *x; int n = 0; if (!b) return -1;
  while (n >= 0 && (x = ct_ssl.PEM_read_bio_X509(b, NULL, ct_no_password, NULL))) { n = use(ctx, x, n) == 1 ? n + 1 : -1; }
  /* Only the end of the text is a good reason to stop. */
  unsigned long e = ct_ssl.ERR_get_error(); if (n >= 0 && (e & 0x7fffff) != 108) n = -1; ct_ssl.BIO_free(b); if (n >= 0) ct_ssl.ERR_clear_error(); return n;
}
static int ct_trust_one(void *ctx, void *x, int i) { (void)i; int ok = ct_ssl.X509_STORE_add_cert(ct_ssl.SSL_CTX_get_cert_store(ctx), x); ct_ssl.X509_free(x); return ok; }
static int ct_show_one(void *ctx, void *x, int i) { if (i) { int ok = (int)ct_ssl.SSL_CTX_ctrl(ctx, CT_ADD_CHAIN, 0, x); if (ok != 1) ct_ssl.X509_free(x); return ok; } int ok = ct_ssl.SSL_CTX_use_certificate(ctx, x); ct_ssl.X509_free(x); return ok; }
static void ct_ctx_free(void *ctx) { if (ctx) ct_ssl.SSL_CTX_free(ctx); }
#endif
/* The certificates that a listener shows. Whoever greets somebody holds them, so that they can be exchanged meanwhile. */
struct ct_show { int users, n; void *base, *otherwise; struct ct_face { char *names; void *ctx; } *faces; };
static pthread_mutex_t ct_show_lock = PTHREAD_MUTEX_INITIALIZER;
static void ct_show_drop(struct ct_show *w) {
  if (!w) return; pthread_mutex_lock(&ct_show_lock); bool last = !--w->users; pthread_mutex_unlock(&ct_show_lock); if (!last) return;
  for (int i = 0; i < w->n; i++) { free(w->faces[i].names); ct_ctx_free(w->faces[i].ctx); }
  free(w->faces); if (w->otherwise != w->base) ct_ctx_free(w->otherwise); ct_ctx_free(w->base); free(w);
}
#if defined(CT_USE_rt_certify_begin) && !defined(CT_JAVA_TLS)
/* The certificate for the name that somebody asked for: first the name itself, then one with a star, then the one for all others. */
static void *ct_face_for(struct ct_show *w, const char *asked) {
  char name[260] = " ", star[260] = " *"; size_t n = asked ? strlen(asked) : 0; if (!n || n > 253) return w->otherwise;
  /* The names stand in one text with spaces around them, so nothing but the signs of a name may be looked for. */
  for (size_t i = 0; i < n; i++) { char c = asked[i]; if (c >= 'A' && c <= 'Z') c = (char)(c + 32); if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' || c == '.')) return w->otherwise; name[i + 1] = c; }
  name[n + 1] = ' '; name[n + 2] = 0; for (int i = 0; i < w->n; i++) if (strstr(w->faces[i].names, name)) return w->faces[i].ctx;
  const char *dot = strchr(name, '.'); if (!dot || dot == name + 1) return w->otherwise;
  strcpy(star + 2, dot); for (int i = 0; i < w->n; i++) if (strstr(w->faces[i].names, star)) return w->faces[i].ctx;
  return w->otherwise;
}
/* OpenSSL asks this for every connection. Whoever asks for a name that is not here hears that, and not which ones there are. */
static int ct_pick(void *ssl, int *alert, void *w) { void *c = ct_face_for(w, ct_ssl.SSL_get_servername(ssl, 0)); if (c && ct_ssl.SSL_set_SSL_CTX(ssl, c)) return 0; *alert = 112; return 2; }
#endif
static const char *ct_distrust(long e) {
  switch (e) {
    case 9: return "its certificate is not valid yet"; case 10: return "its certificate has expired"; case 18: return "it signed its own certificate"; case 19: case 20: case 21: return "nobody that this program trusts has signed its certificate";
    case 7: return "its certificate is not genuine"; case 23: return "its certificate was withdrawn"; case 25: case 32: case 79: return "its certificate was signed with one that may not do that";
    case 26: return "its certificate is not meant for servers"; case 47: case 48: return "its authority may not sign for this name"; case 62: case 64: return "its certificate is for another name"; case 66: case 67: return "a key in its certificates is too weak";
    case 68: return "its certificates are signed in a way that is too weak"; default: return ct_ssl_other(e);
  }
}

static ct_text ct_number(int64_t n) { char b[24]; return ct_copy_text(b, ct_itoa(n, b)); }
static ct_text *ct_say_net(const char *what, ct_text host, int64_t port, const char *why) {
  ct_text n = ct_number(port), p[6] = { { what, (int64_t)strlen(what), 0 }, host, CT_T(", port "), n, CT_T(": "), { why, (int64_t)strlen(why), 0 } }; ct_text *e = ct_fail(ct_cat(6, p)); drop_T(&n); return e;
}
/* All addresses behind a name. `plain`: only a written address is allowed, so nobody is asked. */
static ct_text *ct_look_up(const char *what, ct_text host, int64_t port, bool plain, struct addrinfo **all) {
  if (port < (plain ? 0 : 1) || port > 65535) return ct_say_net(what, host, port, "there is no such port");
  if (!host.len || host.len > 255 || memchr(host.p, 0, (size_t)host.len)) return ct_say_net(what, host, port, "this is not the name of a computer");
  char name[256], number[24]; memcpy(name, host.p, (size_t)host.len); name[host.len] = 0; number[ct_itoa(port, number)] = 0;
  struct addrinfo want = { .ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM, .ai_flags = AI_NUMERICSERV | (plain ? AI_NUMERICHOST | AI_PASSIVE : 0) };
  int e = getaddrinfo(name, number, &want, all); if (!e) return NULL;
  return ct_say_net(what, host, port, plain && e == EAI_NONAME ? "this has to be an address, such as 127.0.0.1" : e == EAI_SYSTEM ? strerror(errno) : gai_strerror(e));
}
#endif

#if (defined(CT_USE_rt_connect) || defined(CT_USE_rt_packets_to) || defined(CT_USE_rt_outside)) && !defined(__wasm__)
/* Whether an address belongs to a computer on the internet. The blocks are those that IANA lists as not reachable from
   everywhere, and those that lead somewhere else, such as into another network through a tunnel. */
static bool ct_outside_4(const unsigned char *b) {
  switch (b[0]) {
    case 0: case 10: case 127: return false;
    case 100: return b[1] < 64 || b[1] > 127; case 169: return b[1] != 254; case 172: return b[1] < 16 || b[1] > 31;
    case 192: return b[1] != 168 && !(b[1] == 0 && (b[2] == 0 || b[2] == 2)) && !(b[1] == 88 && b[2] == 99);
    case 198: return b[1] != 18 && b[1] != 19 && !(b[1] == 51 && b[2] == 100); case 203: return !(b[1] == 0 && b[2] == 113);
    default: return b[0] < 224;
  }
}
static bool ct_outside_6(const unsigned char *b) {
  static const unsigned char mapped[12] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 255, 255 }, bridge[12] = { 0, 100, 255, 155 };
  if (!memcmp(b, mapped, 12) || !memcmp(b, bridge, 12)) return ct_outside_4(b + 12);
  if (b[0] >> 5 != 1) return false;
  if (b[0] == 32 && (b[1] == 2 || (b[1] == 1 && (b[2] < 2 || (b[2] == 13 && b[3] == 184))))) return false;
  return !(b[0] == 63 && b[1] == 255 && b[2] < 16);
}
static bool ct_outside(const struct addrinfo *a) { return a->ai_family == AF_INET ? ct_outside_4((const unsigned char *)&((struct sockaddr_in *)a->ai_addr)->sin_addr) : a->ai_family == AF_INET6 && ct_outside_6(((struct sockaddr_in6 *)a->ai_addr)->sin6_addr.s6_addr); }
#define CT_INSIDE "it is not on the internet, but on this computer or in a private network"
#endif
#ifdef CT_USE_rt_outside
static bool rt_outside(ct_text address) {
#ifndef __wasm__
  char t[64]; unsigned char b[16]; if (address.len < 1 || address.len > 63 || memchr(address.p, 0, (size_t)address.len)) return false;
  memcpy(t, address.p, (size_t)address.len); t[address.len] = 0;
  if (inet_pton(AF_INET, t, b) == 1) return ct_outside_4(b);
  if (inet_pton(AF_INET6, t, b) == 1) return ct_outside_6(b);
#endif
  (void)address; return false;
}
#endif
#ifdef CT_USE_rt_connect
static ty_FI rt_connect(ct_text host, int64_t port, bool outside) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)host; (void)port; (void)outside; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  struct addrinfo *all = NULL; if ((r.e = ct_look_up("can't reach ", host, port, false, &all))) return r;
  const char *why = "it has no address"; bool wanted = true;
  for (struct addrinfo *a = all; a && wanted; a = a->ai_next) {
    if (outside && !ct_outside(a)) { why = CT_INSIDE; continue; }
    int fd = ct_socket(a->ai_family), on = 1; if (fd < 0) { why = strerror(errno); continue; }
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on);
    if (connect(fd, a->ai_addr, a->ai_addrlen)) {
      if (errno != EINPROGRESS && errno != EINTR) { why = strerror(errno); close(fd); continue; }
      /* While there are other addresses to try, one that does not answer gets three seconds. */
      int w = ct_net_wait(fd, POLLOUT, -1, a->ai_next ? ct_clock() + 3000 : 0), bad = 0; socklen_t n = sizeof bad;
      if (w == CT_NOT_WANTED) { wanted = false; close(fd); break; }
      if (w == CT_LATE) { why = "there is no answer"; close(fd); continue; }
      if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &bad, &n) || bad) { why = strerror(bad ? bad : errno); close(fd); continue; }
    }
    freeaddrinfo(all); r.v = ct_open(fd); return r;
  }
  freeaddrinfo(all); r.e = wanted ? ct_say_net("can't reach ", host, port, why) : ct_fail(CT_UNWANTED);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_listen
static ty_FI rt_listen(ct_text address, int64_t port) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)address; (void)port; r.e = ct_fail(CT_NO_NET);
#else
  struct addrinfo *a = NULL; if ((r.e = ct_look_up("can't listen on ", address, port, true, &a))) return r;
  int fd = ct_socket(a->ai_family), on = 1, off = 0; if (fd >= 0) setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
  if (fd >= 0 && a->ai_family == AF_INET6) setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &off, sizeof off);
  if (fd < 0 || bind(fd, a->ai_addr, a->ai_addrlen) || listen(fd, SOMAXCONN)) { r.e = ct_say_net("can't listen on ", address, port, strerror(errno)); if (fd >= 0) close(fd); }
  else r.v = ct_open(fd);
  freeaddrinfo(a);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_port
static int64_t rt_port(int64_t id) {
#ifndef __wasm__
  struct sockaddr_storage a; socklen_t n = sizeof a;
  if (ct_sock_of(id) && !getsockname((int)(id % CT_SOCKS), (struct sockaddr *)&a, &n)) return ntohs(a.ss_family == AF_INET6 ? ((struct sockaddr_in6 *)&a)->sin6_port : ((struct sockaddr_in *)&a)->sin_port);
#endif
  (void)id; return 0;
}
#endif
#ifdef CT_USE_rt_address
/* The address of the other side. One that came in through IPv6 but is not of that kind is written the usual way. */
static ct_text rt_address(int64_t id) {
#ifndef __wasm__
  struct sockaddr_storage a; socklen_t n = sizeof a; char b[128];
  if (ct_sock_of(id) && !getpeername((int)(id % CT_SOCKS), (struct sockaddr *)&a, &n) && a.ss_family != AF_UNIX && !getnameinfo((struct sockaddr *)&a, n, b, sizeof b, NULL, 0, NI_NUMERICHOST)) { char *p = strncmp(b, "::ffff:", 7) || !strchr(b, '.') ? b : b + 7; return ct_copy_text(p, (int64_t)strlen(p)); }
#endif
  (void)id; return CT_T("");
}
#endif
#ifdef CT_USE_rt_asked
/* The name that the other side asked for while the encryption was agreed on, in small letters. What is no name comes as "?", so that it
   can't pass for one, and can't pass for asking for none either. */
static ct_text rt_asked(int64_t id) {
#if !defined(__wasm__) && !defined(CT_JAVA_TLS)
  ct_sock *s = ct_sock_of(id); if (!s || !s->tls) return CT_T(""); char name[256]; size_t n = 0; bool odd = false;
  pthread_mutex_lock(&s->tls->lock); const char *asked = ct_ssl.SSL_get_servername(s->tls->ssl, 0); if (asked) { n = strlen(asked); odd = !n || n > 253; if (!odd) memcpy(name, asked, n); } pthread_mutex_unlock(&s->tls->lock);
  for (size_t i = 0; i < n && !odd; i++) { char c = name[i]; if (c >= 'A' && c <= 'Z') name[i] = c = (char)(c + 32); odd = !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' || c == '.'); }
  return odd ? CT_T("?") : ct_copy_text(name, (int64_t)n);
#else
  (void)id; return CT_T("");
#endif
}
#endif

/* A program that serves is asked to stop with the usual signals. The first one is a request, and the second one ends it. */
#if defined(CT_USE_rt_watch) || defined(CT_USE_rt_accept) || defined(CT_USE_rt_packet_read) || defined(CT_USE_rt_stopping) || defined(CT_USE_rt_next)
#ifndef __wasm__
static int ct_stop_pipe[2] = { -1, -1 }, ct_watching; static struct sigaction ct_before[2]; static const int ct_signals[2] = { SIGTERM, SIGINT };
static void ct_asked_to_stop(int s) { int e = errno; (void)s; ssize_t n = write(ct_stop_pipe[1], "", 1); (void)n; errno = e; }
#endif
#endif
#ifdef CT_USE_rt_watch
static bool rt_watch(bool start) {
#if !defined(__wasm__) && !defined(CT_LIBRARY)
  pthread_mutex_lock(&ct_bell_lock);
  if (start && !ct_watching++) {
    if (ct_stop_pipe[0] < 0 && !pipe(ct_stop_pipe)) { ct_quiet(ct_stop_pipe[0]); ct_quiet(ct_stop_pipe[1]); }
    struct sigaction a = { .sa_handler = ct_asked_to_stop, .sa_flags = SA_RESTART | SA_RESETHAND }; sigemptyset(&a.sa_mask);
    if (ct_stop_pipe[0] >= 0) for (int i = 0; i < 2; i++) sigaction(ct_signals[i], &a, &ct_before[i]);
  } else if (!start && !--ct_watching && ct_stop_pipe[0] >= 0) for (int i = 0; i < 2; i++) sigaction(ct_signals[i], &ct_before[i], NULL);
  pthread_mutex_unlock(&ct_bell_lock);
#endif
  return start;
}
#endif
#ifdef CT_USE_rt_stopping
/* Whether the program was asked to stop. Only looks, so that those who wait for calls see it as well. */
static bool rt_stopping(void) {
#ifdef __wasm__
  return false;
#else
  struct pollfd p = { .fd = ct_stop_pipe[0], .events = POLLIN }; return p.fd >= 0 && poll(&p, 1, 0) > 0;
#endif
}
#endif
/* Packets (UDP). Each is sent and read whole, and the sender of one that came in is kept, so that the answer goes back to it. */
#if (defined(CT_USE_rt_packets_to) || defined(CT_USE_rt_packets_on)) && !defined(__wasm__)
/* The system does not lower the size of packets because of a message that anybody on the way could have made up. */
static void ct_packet_ways(int fd, int family) {
  int v = 0; (void)v; (void)fd; (void)family;
#if defined(IP_MTU_DISCOVER) && defined(IP_PMTUDISC_OMIT)
  v = IP_PMTUDISC_OMIT; setsockopt(fd, IPPROTO_IP, IP_MTU_DISCOVER, &v, sizeof v);
#endif
#if defined(IPV6_MTU_DISCOVER) && defined(IPV6_PMTUDISC_OMIT)
  v = IPV6_PMTUDISC_OMIT; if (family == AF_INET6) setsockopt(fd, IPPROTO_IPV6, IPV6_MTU_DISCOVER, &v, sizeof v);
#endif
}
#endif
#ifdef CT_USE_rt_packets_to
/* A place for packets to one other side. The system drops those of everybody else. Nothing is sent yet. */
static ty_FI rt_packets_to(ct_text host, int64_t port, bool outside) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)host; (void)port; (void)outside; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  struct addrinfo *all = NULL; if ((r.e = ct_look_up("can't reach ", host, port, false, &all))) return r;
  const char *why = "it has no address";
  for (struct addrinfo *a = all; a; a = a->ai_next) {
    if (outside && !ct_outside(a)) { why = CT_INSIDE; continue; }
    int fd = ct_socket_of(a->ai_family, SOCK_DGRAM); if (fd < 0) { why = strerror(errno); continue; }
    ct_packet_ways(fd, a->ai_family); if (connect(fd, a->ai_addr, a->ai_addrlen)) { why = strerror(errno); close(fd); continue; }
    freeaddrinfo(all); r.v = ct_open(fd); return r;
  }
  freeaddrinfo(all); r.e = ct_say_net("can't reach ", host, port, why);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_packets_on
static ty_FI rt_packets_on(ct_text address, int64_t port) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)address; (void)port; r.e = ct_fail(CT_NO_NET);
#else
  struct addrinfo *a = NULL; if ((r.e = ct_look_up("can't listen on ", address, port, true, &a))) return r;
  int fd = ct_socket_of(a->ai_family, SOCK_DGRAM), on = 1, off = 0; (void)on;
  if (fd >= 0) {
    ct_packet_ways(fd, a->ai_family);
    /* A computer can have several addresses. An answer has to come from the one that was asked, or nobody waits for it. */
#ifdef IP_PKTINFO
    setsockopt(fd, IPPROTO_IP, IP_PKTINFO, &on, sizeof on);
#endif
    if (a->ai_family == AF_INET6) {
      setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &off, sizeof off);
#ifdef IPV6_RECVPKTINFO
      setsockopt(fd, IPPROTO_IPV6, IPV6_RECVPKTINFO, &on, sizeof on);
#endif
    }
  }
  /* Without SO_REUSEADDR: with it, a second program could take the packets of the first one. */
  if (fd < 0 || bind(fd, a->ai_addr, a->ai_addrlen)) { r.e = ct_say_net("can't listen on ", address, port, strerror(errno)); if (fd >= 0) close(fd); }
  else r.v = ct_open(fd);
  freeaddrinfo(a);
#endif
  return r;
}
#endif
#if (defined(CT_USE_rt_packet_read) || defined(CT_USE_rt_packet_send) || defined(CT_USE_rt_nearby)) && !defined(__wasm__)
/* The C library shows its own `in6_pktinfo` only to programs that ask for all of its extensions. */
typedef struct { struct in6_addr at; unsigned int through; } ct_asked_6;
/* Who sent a packet, and which address of this computer it was for: `kind` is 4 or 6, or 0 if the system did not say. */
typedef struct { struct sockaddr_storage who; socklen_t size; int kind; struct in_addr four; ct_asked_6 six; } ct_sender;
typedef union { struct cmsghdr first; char room[256]; } ct_extra;
#endif
#ifdef CT_USE_rt_packet_read
#ifndef __wasm__
/* Many tasks can serve one place. If all of them watched it, every packet would wake them all, and all but one for nothing. So they
   take turns: one watches, and the others wait for their turn. A place keeps its lock for good, because somebody could still look at it. */
typedef struct { pthread_mutex_t lock; pthread_cond_t free; bool taken; } ct_turn;
static ct_turn *ct_turns[CT_SOCKS]; static pthread_mutex_t ct_turns_lock = PTHREAD_MUTEX_INITIALIZER;
static ct_turn *ct_turn_take(int fd) {
  pthread_mutex_lock(&ct_turns_lock); ct_turn *t = ct_turns[fd];
  if (!t && (t = calloc(1, sizeof *t))) { pthread_mutex_init(&t->lock, NULL); pthread_cond_init(&t->free, NULL); ct_turns[fd] = t; }
  pthread_mutex_unlock(&ct_turns_lock); if (!t) return NULL;
  /* Not a lock that is held the whole time: the thread sanitizer passes no signal on to somebody who waits for a lock. */
  pthread_mutex_lock(&t->lock); while (t->taken) pthread_cond_wait(&t->free, &t->lock); t->taken = true; pthread_mutex_unlock(&t->lock); return t;
}
static void ct_turn_give(ct_turn *t) { pthread_mutex_lock(&t->lock); t->taken = false; pthread_cond_signal(&t->free); pthread_mutex_unlock(&t->lock); }
#endif
/* Waits for the next packet of at most `most` bytes. Gives what is in it, the address and the port of its sender, and what an answer
   needs. A longer one is dropped, and gives one empty text. Gives nothing if `stops` and the program was asked to stop. */
static ty_FLT rt_packet_read(int64_t id, int64_t most, bool stops) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)id; (void)most; (void)stops; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_sock_of(id)) { r.e = ct_fail(CT_CLOSED); return r; } int fd = (int)(id % CT_SOCKS);
  if (most < 0) most = 0; if (most > 65535) most = 65535; char *b = ct_alloc(most + 1);
  /* Only for those who serve. Others may have a limit on their time, and waiting for a turn does not look at that. */
  ct_turn *turn = NULL; if (stops) { /* What was printed so far must not wait as well. */ fflush(stdout); turn = ct_turn_take(fd); }
  for (;;) {
    int w = ct_net_wait(fd, POLLIN, stops ? ct_stop_pipe[0] : -1, 0); if (w == CT_ALSO) break;
    if (w == CT_NOT_WANTED) { r.e = ct_fail(CT_UNWANTED); break; }
    ct_sender from; memset(&from, 0, sizeof from); ct_extra extra; struct iovec v = { b, (size_t)most + 1 };
    struct msghdr m = { .msg_name = &from.who, .msg_namelen = sizeof from.who, .msg_iov = &v, .msg_iovlen = 1, .msg_control = &extra, .msg_controllen = sizeof extra };
    ssize_t n = recvmsg(fd, &m, 0);
    if (n < 0) {
      /* Another task may have been faster. */
      if (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK) continue;
      r.e = ct_os_fail(CT_T("waiting for a packet")); break;
    }
    from.size = m.msg_namelen;
    for (struct cmsghdr *c = CMSG_FIRSTHDR(&m); c; c = CMSG_NXTHDR(&m, c)) {
#ifdef IP_PKTINFO
      if (c->cmsg_level == IPPROTO_IP && c->cmsg_type == IP_PKTINFO) { struct in_pktinfo i; memcpy(&i, CMSG_DATA(c), sizeof i); from.kind = 4; from.four = i.ipi_spec_dst; }
#endif
#ifdef IPV6_PKTINFO
      if (c->cmsg_level == IPPROTO_IPV6 && c->cmsg_type == IPV6_PKTINFO) { memcpy(&from.six, CMSG_DATA(c), sizeof from.six); from.kind = 6; }
#endif
    }
    char a[128], *p = a; int64_t port = ntohs(from.who.ss_family == AF_INET6 ? ((struct sockaddr_in6 *)&from.who)->sin6_port : ((struct sockaddr_in *)&from.who)->sin_port);
    /* Nobody can be answered at port 0, so nobody honest sends from there. */
    if (!port || getnameinfo((struct sockaddr *)&from.who, from.size, a, sizeof a, NULL, 0, NI_NUMERICHOST)) continue;
    if (n > most || (m.msg_flags & MSG_TRUNC)) { push_LT(&r.v, CT_T("")); break; }
    if (!strncmp(a, "::ffff:", 7) && strchr(a, '.')) p += 7;
    push_LT(&r.v, ct_copy_text(b, n)); push_LT(&r.v, ct_copy_text(p, (int64_t)strlen(p))); push_LT(&r.v, ct_number(port)); push_LT(&r.v, ct_copy_text((char *)&from, sizeof from)); break;
  }
  if (turn) ct_turn_give(turn);
  ct_free(b);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_packet_send
/* Sends one packet: to the other side of this place, or as the answer to the one that `to` came with. */
static ty_FN rt_packet_send(int64_t id, ct_text data, ct_text to) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; (void)data; (void)to; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_sock_of(id)) { r.e = ct_fail(CT_CLOSED); return r; } int fd = (int)(id % CT_SOCKS);
  ct_sender s; ct_extra extra; memset(&extra, 0, sizeof extra); struct iovec v = { (char *)data.p, (size_t)data.len }; struct msghdr m = { .msg_iov = &v, .msg_iovlen = 1 };
  if (to.len) {
    if (to.len != (int64_t)sizeof s) { r.e = ct_fail(CT_T("this packet has no sender")); return r; }
    memcpy(&s, to.p, sizeof s); m.msg_name = &s.who; m.msg_namelen = s.size;
    int level = 0, type = 0; size_t n = 0; const void *with = NULL; (void)level; (void)type;
#ifdef IP_PKTINFO
    struct in_pktinfo four = { .ipi_spec_dst = s.four }; if (s.kind == 4 && s.four.s_addr) { level = IPPROTO_IP; type = IP_PKTINFO; with = &four; n = sizeof four; }
#endif
#ifdef IPV6_PKTINFO
    /* A group is no sender. An address that only counts on one cable needs to know which. */
    if (s.kind == 6 && s.six.at.s6_addr[0] != 255) { if (!IN6_IS_ADDR_LINKLOCAL(&s.six.at)) s.six.through = 0; level = IPPROTO_IPV6; type = IPV6_PKTINFO; with = &s.six; n = sizeof s.six; }
#endif
    if (with) {
      m.msg_control = &extra; m.msg_controllen = CMSG_SPACE(n); struct cmsghdr *c = CMSG_FIRSTHDR(&m); c->cmsg_level = level; c->cmsg_type = type; c->cmsg_len = CMSG_LEN(n); memcpy(CMSG_DATA(c), with, n);
    }
  }
  for (;;) {
    if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); break; }
    if (sendmsg(fd, &m, MSG_NOSIGNAL) >= 0) break;
    if (errno == EINTR) continue;
    if (errno == EMSGSIZE) { ct_text n = ct_number(data.len), p[3] = { CT_T("a packet of "), n, CT_T(" bytes is too large") }; r.e = ct_fail(ct_cat(3, p)); drop_T(&n); break; }
    if (errno != EAGAIN && errno != EWOULDBLOCK && errno != ENOBUFS) { r.e = ct_os_fail(CT_T("sending a packet")); break; }
    /* A full queue of the network card does not show up as something to wait for. */
    int64_t until = errno == ENOBUFS ? ct_clock() + 10 : 0; if (ct_net_wait(until ? -1 : fd, POLLOUT, -1, until) == CT_NOT_WANTED) { r.e = ct_fail(CT_UNWANTED); break; }
  }
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_nearby
#ifndef __wasm__
/* A network that this computer is part of, and where one address stands for everybody. `card` is the network card. */
typedef struct { struct in_addr own, mask, all; int card; } ct_near;
/* Finds them, all or only those with a name from `only`. Gives how many, or -1 with the reason in `e`. */
static int ct_networks(ct_near *to, int most, ty_LT only, ct_text **e) {
  struct ifaddrs *list = NULL; int n = 0; if (getifaddrs(&list)) { *e = ct_os_fail(CT_T("looking for the networks of this computer")); return -1; }
  bool *found = ct_alloc(only.len + 1); memset(found, 0, (size_t)only.len + 1);
  for (struct ifaddrs *a = list; a; a = a->ifa_next) {
    if (!a->ifa_addr || a->ifa_addr->sa_family != AF_INET || !a->ifa_netmask || !a->ifa_broadaddr) continue;
    if (!(a->ifa_flags & IFF_UP) || !(a->ifa_flags & IFF_BROADCAST) || (a->ifa_flags & (IFF_LOOPBACK | IFF_POINTOPOINT))) continue;
    bool wanted = !only.len; size_t l = strlen(a->ifa_name);
    for (int64_t i = 0; i < only.len; i++) if (only.d[i].len == (int64_t)l && !memcmp(only.d[i].p, a->ifa_name, l)) wanted = found[i] = true;
    if (!wanted || n >= most) continue;
    ct_near w = { ((struct sockaddr_in *)a->ifa_addr)->sin_addr, ((struct sockaddr_in *)a->ifa_netmask)->sin_addr, ((struct sockaddr_in *)a->ifa_broadaddr)->sin_addr, (int)if_nametoindex(a->ifa_name) };
    /* In a network of one or two there is nobody else to ask. The address for everybody is worked out again, because a wrong one could lead outside. */
    if ((ntohl(w.mask.s_addr) & 3) == 0 && w.all.s_addr == (w.own.s_addr | ~w.mask.s_addr)) to[n++] = w;
  }
  freeifaddrs(list); int64_t missing = -1; for (int64_t i = 0; i < only.len && missing < 0; i++) if (!found[i]) missing = i;
  ct_free(found); if (missing < 0) return n;
  ct_text p[3] = { CT_T("this computer has no network `"), only.d[missing], CT_T("` where everybody can be asked") }; *e = ct_fail(ct_cat(3, p)); return -1;
}
static bool ct_ask_near(int fd, const ct_near *w, int64_t port, ct_text question) {
  struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr = w->all };
  ct_extra extra; memset(&extra, 0, sizeof extra); (void)extra; struct iovec v = { (char *)question.p, (size_t)question.len }; struct msghdr m = { .msg_name = &to, .msg_namelen = sizeof to, .msg_iov = &v, .msg_iovlen = 1 };
#ifdef IP_PKTINFO
  /* Two cards can be in the same network. Each asks through its own. */
  struct in_pktinfo from; memset(&from, 0, sizeof from); from.ipi_ifindex = w->card; from.ipi_spec_dst = w->own; m.msg_control = &extra; m.msg_controllen = CMSG_SPACE(sizeof from);
  struct cmsghdr *c = CMSG_FIRSTHDR(&m); c->cmsg_level = IPPROTO_IP; c->cmsg_type = IP_PKTINFO; c->cmsg_len = CMSG_LEN(sizeof from); memcpy(CMSG_DATA(c), &from, sizeof from);
#endif
  ssize_t n; do n = sendmsg(fd, &m, MSG_NOSIGNAL); while (n < 0 && errno == EINTR); return n >= 0;
}
/* One device that sends without end must not leave room for no other. */
#define CT_NEAR_EACH 8
#endif
/* Asks everybody in the networks of this computer the same thing, three times in `wait` ms, because packets get lost. Gives for each different
   answer what is in it, and the address and port that it came from. What is too long, or comes from somewhere else, is dropped. */
static ty_FLT rt_nearby(int64_t port, ct_text question, int64_t most, int64_t wait, int64_t at_most, ty_LT only) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)port; (void)question; (void)most; (void)wait; (void)at_most; (void)only; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  ct_near w[64]; int n = ct_networks(w, 64, only, &r.e); if (n < 0) return r;
  if (!n) { r.e = ct_fail(CT_T("this computer is in no network where everybody can be asked")); return r; }
  int fd = ct_socket_of(AF_INET, SOCK_DGRAM), on = 1, ttl = 1; if (fd < 0) { r.e = ct_os_fail(CT_T("asking the devices nearby")); return r; }
  /* No router passes a packet on that may only make one step. */
  setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &on, sizeof on); setsockopt(fd, IPPROTO_IP, IP_TTL, &ttl, sizeof ttl);
  int64_t start = ct_clock(), end = start + wait; int asked = 0; char *b = ct_alloc(most + 1);
  while (r.v.len / 3 < at_most) {
    int64_t now = ct_clock(), next = asked < 3 ? start + wait * asked / 3 : end; if (now >= end) break;
    if (asked < 3 && now >= next) {
      bool sent = false; int why = 0; for (int i = 0; i < n; i++) if (ct_ask_near(fd, &w[i], port, question)) sent = true; else why = errno;
      if (!asked++ && !sent && why != EAGAIN && why != EWOULDBLOCK && why != ENOBUFS) { errno = why; r.e = ct_os_fail(CT_T("asking the devices nearby")); break; }
      continue;
    }
    int got = ct_net_wait(fd, POLLIN, -1, next); if (got == CT_NOT_WANTED) { r.e = ct_fail(CT_UNWANTED); break; } if (got == CT_LATE) continue;
    struct sockaddr_in from; memset(&from, 0, sizeof from); socklen_t size = sizeof from; ssize_t l = recvfrom(fd, b, (size_t)most + 1, 0, (struct sockaddr *)&from, &size);
    if (l < 0 && errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) { r.e = ct_os_fail(CT_T("waiting for a packet")); break; }
    if (l < 0 || l > most || !from.sin_port) continue;
    bool near = false; for (int i = 0; i < n; i++) if ((from.sin_addr.s_addr & w[i].mask.s_addr) == (w[i].own.s_addr & w[i].mask.s_addr)) near = true;
    char a[INET_ADDRSTRLEN]; if (!near || !inet_ntop(AF_INET, &from.sin_addr, a, sizeof a)) continue;
    ct_text who = { a, (int64_t)strlen(a), 0 }, at = ct_number(ntohs(from.sin_port)); int same = 0; bool again = false;
    for (int64_t i = 0; i < r.v.len && !again; i += 3) {
      ct_text d = r.v.d[i], x = r.v.d[i + 1], y = r.v.d[i + 2]; if (x.len != who.len || memcmp(x.p, who.p, (size_t)who.len)) continue;
      same++; again = d.len == l && !memcmp(d.p, b, (size_t)l) && y.len == at.len && !memcmp(y.p, at.p, (size_t)at.len);
    }
    if (again || same >= CT_NEAR_EACH) { drop_T(&at); continue; }
    push_LT(&r.v, ct_copy_text(b, l)); push_LT(&r.v, ct_copy_text(a, who.len)); push_LT(&r.v, at);
  }
  ct_free(b); close(fd); if (r.e) { ct_text *e = r.e; drop_LT(&r.v); r = (ty_FLT){ .e = e }; }
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_accept
/* Waits for the next one that calls. Gives -1 if `stops` and the program was asked to stop. */
static ty_FI rt_accept(int64_t id, bool stops) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)id; (void)stops; r.e = ct_fail(CT_NO_NET);
#else
  int from = (int)(id % CT_SOCKS); if (!ct_sock_of(id)) { r.e = ct_fail(CT_T("this program no longer listens there")); return r; }
  for (;;) {
    int w = ct_net_wait(from, POLLIN, stops ? ct_stop_pipe[0] : -1, 0); if (w == CT_ALSO) { r.v = -1; return r; }
    if (w == CT_NOT_WANTED) { r.e = ct_fail(CT_UNWANTED); return r; }
#ifdef SOCK_CLOEXEC
    int fd = accept4(from, NULL, NULL, SOCK_CLOEXEC), on = 1;
#else
    int fd = accept(from, NULL, NULL), on = 1;
#endif
    if (fd >= CT_SOCKS) { close(fd); fd = -1; errno = EMFILE; }
    if (fd >= 0) { ct_quiet(fd); setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on); r.v = ct_open(fd); return r; }
    if (errno == EBADF || errno == EINVAL || errno == ENOTSOCK || errno == EOPNOTSUPP || errno == EFAULT) { r.e = ct_os_fail(CT_T("waiting for a connection")); return r; }
    /* With too many files open, there is one waiting that can't be let in. Others have to end first. */
    if (errno == EMFILE || errno == ENFILE || errno == ENOBUFS || errno == ENOMEM) { w = ct_net_wait(-1, 0, stops ? ct_stop_pipe[0] : -1, ct_clock() + 100); if (w == CT_ALSO) { r.v = -1; return r; } }
  }
#endif
  return r;
}
#endif
#ifndef __wasm__
/* Gets the next piece from the other side. Gives how much, 0 at the end, -1 for an error, and -2 if it is not wanted. */
static int64_t ct_fetch(int fd, char *to, int64_t room) {
  if (ct_socks[fd].tls) return ct_tls_move(ct_socks[fd].tls, to, NULL, room);
  for (;;) {
    if (!ct_wanted()) return -2;
    ssize_t n = recv(fd, to, (size_t)room, 0); if (n >= 0) return n;
    if (errno == EINTR) continue; if (errno != EAGAIN && errno != EWOULDBLOCK) return -1;
    if (ct_net_wait(fd, POLLIN, -1, 0) == CT_NOT_WANTED) return -2;
  }
}
static bool ct_take(ct_sock *s, int what) { return !(__atomic_fetch_or(&s->busy, what, __ATOMIC_ACQUIRE) & what); }
static void ct_give(ct_sock *s, int what) { __atomic_fetch_and(&s->busy, ~what, __ATOMIC_RELEASE); }
static ct_text *ct_net_error(int64_t n) {
  if (n == -3) return ct_fail(CT_T("the other side is gone without saying that it was done, so something may be missing"));
  if (n == -4) return ct_two("the encryption broke: ", ct_ssl_why("it ended early"));
  return n == -2 ? ct_fail(CT_UNWANTED) : ct_os_fail(CT_T("the connection broke"));
}
#define CT_READ_TWICE CT_T("two tasks read from this connection at the same time")
#endif
#ifdef CT_USE_rt_next
/* Waits until something comes in, or the other side ends. False if the program was asked to stop before that. If the time is up,
   the one who reads says so. */
static bool rt_next(int64_t id) {
#ifdef __wasm__
  (void)id; return true;
#else
  ct_sock *s = ct_sock_of(id); if (!s || s->len) return true; int fd = (int)(id % CT_SOCKS);
  if (s->tls && ct_tls_held(s->tls)) return true;
  struct pollfd p = { .fd = fd, .events = POLLIN }; if (poll(&p, 1, 0) > 0) return true;
  return ct_net_wait(fd, POLLIN, ct_stop_pipe[0], 0) != CT_ALSO;
#endif
}
#endif
#ifdef CT_USE_rt_read
/* What has come in, at most `most` bytes. Waits until there is something. Empty at the end. */
static ty_FT rt_read(int64_t id, int64_t most) {
  ty_FT r = { 0 };
#ifdef __wasm__
  (void)id; (void)most; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if (most <= 0) return r; if (most > CT_PIECE) most = CT_PIECE;
  if (!ct_take(s, 1)) { r.e = ct_fail(CT_READ_TWICE); return r; }
  if (s->len) { int64_t n = s->len < most ? s->len : most; r.v = ct_copy_text(s->held + s->at, n); s->at += n; s->len -= n; if (!s->len) s->at = 0; }
  else {
    char *b = ct_alloc(most); int64_t n = ct_fetch((int)(id % CT_SOCKS), b, most);
    if (n < 0) r.e = ct_net_error(n); else r.v = ct_copy_text(b, n); ct_free(b);
  }
  ct_give(s, 1);
#endif
  return r;
}
#endif
#if defined(CT_USE_rt_line) || defined(CT_USE_rt_message)
/* What came in too early belongs to the connection, and not to whoever reads from it at the moment. */
static void *ct_alloc_apart(int64_t n) {
#ifdef CT_POOLS
  ct_pool *p = ct_pool_now; ct_pool_now = NULL; void *b = ct_alloc(n); ct_pool_now = p; return b;
#else
  return ct_alloc(n);
#endif
}
/* Room for at least `n` more bytes behind what is held. */
#ifndef __wasm__
static void ct_make_room(ct_sock *s, int64_t n) {
  if (s->at) { memmove(s->held, s->held + s->at, (size_t)s->len); s->at = 0; }
  if (s->cap - s->len < n) { int64_t cap = s->cap ? s->cap * 2 : 8192; while (cap - s->len < n) cap *= 2; char *b = ct_alloc_apart(cap); if (s->len) memcpy(b, s->held, (size_t)s->len); ct_free(s->held); s->held = b; s->cap = cap; }
}
#endif
#endif
#ifdef CT_USE_rt_message
/* One whole message of PostgreSQL: a letter, a length of four bytes that counts itself, and the rest. */
static ty_FT rt_message(int64_t id, int64_t most) {
  ty_FT r = { 0 };
#ifdef __wasm__
  (void)id; (void)most; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if (!ct_take(s, 1)) { r.e = ct_fail(CT_READ_TWICE); return r; }
  for (int64_t whole = 5;;) {
    if (s->len >= 5) {
      const unsigned char *p = (const unsigned char *)s->held + s->at; int64_t n = (int64_t)p[1] << 24 | p[2] << 16 | p[3] << 8 | p[4]; if (n < 4 || n >= most) { r.e = ct_fail(n < 4 ? CT_T("this is not a message from PostgreSQL") : CT_T("a message from the database is too large")); break; } whole = n + 1;
      if (s->len >= whole) { r.v = ct_copy_text((const char *)p, whole); s->at += whole; s->len -= whole; if (!s->len) { s->at = 0; if (s->cap > 1 << 20) { ct_free(s->held); s->held = NULL; s->cap = 0; } } break; }
    }
    ct_make_room(s, whole - s->len < 4096 ? 4096 : whole - s->len); int64_t n = ct_fetch((int)(id % CT_SOCKS), s->held + s->len, s->cap - s->len);
    if (n < 0) { r.e = ct_net_error(n); break; }
    if (!n) { r.e = ct_fail(CT_T("the other side ended the connection")); break; }
    s->len += n;
  }
  ct_give(s, 1);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_line
/* One line without its end, or an empty list when there are no more. */
static ty_FLT rt_line(int64_t id, int64_t most, bool strict) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)id; (void)most; (void)strict; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if (most < 0) most = 0;
  if (!ct_take(s, 1)) { r.e = ct_fail(CT_READ_TWICE); return r; }
  for (int64_t seen = 0;;) {
    char *p = s->held + s->at, *end = s->len > seen ? memchr(p + seen, '\n', (size_t)(s->len - seen)) : NULL;
    if (end) {
      int64_t n = end - p, whole = n + 1; if (n && p[n - 1] == '\r') n--; else if (strict) { r.e = ct_fail(CT_T("a line ends in the wrong way")); break; } if (n > most) goto large;
      push_LT(&r.v, ct_copy_text(p, n)); s->at += whole; s->len -= whole; if (!s->len) s->at = 0; break;
    }
    /* Room for the two characters at the end. */
    seen = s->len; if (seen > most + 1 || seen - 1 > most) { large:; ct_text m = ct_number(most), w[3] = { CT_T("a line is longer than "), m, CT_T(" bytes") }; r.e = ct_fail(ct_cat(3, w)); drop_T(&m); break; }
    ct_make_room(s, 4096); int64_t n = ct_fetch((int)(id % CT_SOCKS), s->held + s->len, s->cap - s->len);
    if (n < 0) { r.e = ct_net_error(n); break; }
    if (!n) { if (s->len) r.e = ct_fail(CT_T("the connection ended in the middle of a line")); break; }
    s->len += n;
  }
  ct_give(s, 1);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_send
static ty_FN rt_send(int64_t id, ct_text data) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; (void)data; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } int fd = (int)(id % CT_SOCKS);
  if (!ct_take(s, 2)) { r.e = ct_fail(CT_T("two tasks send to this connection at the same time")); return r; }
  for (int64_t at = 0; at < data.len;) {
    if (!ct_wanted()) { r.e = ct_net_error(-2); break; }
    if (s->tls) { int64_t n = ct_tls_move(s->tls, NULL, data.p + at, data.len - at); if (n > 0) { at += n; continue; } r.e = ct_net_error(n ? n : -3); break; }
    ssize_t n = send(fd, data.p + at, (size_t)(data.len - at), MSG_NOSIGNAL); if (n >= 0) { at += n; continue; }
    if (errno == EINTR) continue; if (errno != EAGAIN && errno != EWOULDBLOCK) { r.e = ct_net_error(-1); break; }
    if (ct_net_wait(fd, POLLOUT, -1, 0) == CT_NOT_WANTED) { r.e = ct_net_error(-2); break; }
  }
  ct_give(s, 2);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_protect
/* Encrypts a connection that this program made, and makes sure that the other side is who it should be. `trust` is empty for
   the system's own list, or holds one text with certificates. */
static ty_FN rt_protect(int64_t id, ct_text host, int64_t port, ty_LT trust) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; (void)host; (void)port; (void)trust; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if ((r.e = ct_ssl_ready())) return r;
  /* What came in before the encryption could be from anybody, and must not be taken for something that came through it. */
  if (s->tls || s->len) { r.e = ct_fail(CT_T("this connection can't be encrypted any more")); return r; }
  if (host.len < 1 || host.len > 255 || memchr(host.p, 0, (size_t)host.len)) { r.e = ct_say_net("no safe connection to ", host, port, "its name can't be checked"); return r; }
  char name[256]; unsigned char address[16]; int64_t n = host.len; memcpy(name, host.p, (size_t)n); if (n > 1 && name[n - 1] == '.') n--; name[n] = 0;
  bool number = inet_pton(AF_INET, name, address) == 1 || inet_pton(AF_INET6, name, address) == 1;
#ifdef CT_JAVA_TLS
  ct_text p[3] = { { name, (int64_t)strlen(name), 0 }, { (char *)address, number ? strchr(name, ':') ? 16 : 4 : 0, 0 }, trust.len ? trust.d[0] : (ct_text){ "", -1, 0 } }; void *engine = NULL;
  ct_said made = ct_java_call(NULL, 'o', 3, p, &engine); ct_java_note(&made); free(made.all); struct ct_tls *t = engine ? ct_tls_hold((int)(id % CT_SOCKS), engine) : NULL;
  if (!t) { r.e = ct_two("", ct_ssl_why("this connection can't be encrypted")); ct_ssl_forget(); return r; } s->tls = t;
  int ok = ct_tls_agree(t, false); if (ok == 1) return r; if (ok == -2) { r.e = ct_fail(CT_UNWANTED); return r; }
  long why = t->distrust;
#else
  void *ctx = ct_ssl_system, *own = NULL;
  if (trust.len) {
    ctx = own = ct_ssl_new(false); int all = own ? ct_certificates(trust.d[0], ct_trust_one, own) : -1; if (own) ct_ssl.X509_STORE_set_flags(ct_ssl.SSL_CTX_get_cert_store(own), CT_PARTIAL_CHAIN);
    if (all < 1) { r.e = all ? ct_two("the certificates to trust can't be read: ", ct_ssl_why("they are damaged")) : ct_fail(CT_T("there is no certificate in the text to trust")); ct_ctx_free(own); return r; }
  }
  struct ct_tls *t = ct_tls_new((int)(id % CT_SOCKS), ctx); ct_ctx_free(own); if (!t) { r.e = ct_two("this connection can't be encrypted: ", ct_ssl_why("there is no memory")); return r; } s->tls = t;
  ct_ssl.SSL_set_hostflags(t->ssl, CT_NO_PARTIAL_WILDCARDS | CT_NEVER_SUBJECT);
  if (number ? ct_ssl.X509_VERIFY_PARAM_set1_ip_asc(ct_ssl.SSL_get0_param(t->ssl), name) != 1 : ct_ssl.SSL_set1_host(t->ssl, name) != 1 || ct_ssl.SSL_ctrl(t->ssl, CT_SET_NAME, 0, name) != 1) { r.e = ct_say_net("no safe connection to ", host, port, "its name can't be checked"); return r; }
  int ok = ct_tls_agree(t, false); if (ok == 1) return r; if (ok == -2) { r.e = ct_fail(CT_UNWANTED); return r; }
  long why = ct_ssl.SSL_get_verify_result(t->ssl);
#endif
  r.e = why ? ct_say_net("can't trust ", host, port, ct_distrust(why)) : ct_say_net("no safe connection to ", host, port, ct_ssl_why(t->cut ? "it hung up" : "the connection broke")); ct_ssl_forget();
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_certify
/* Certificates and keys for those who call. They are gathered one by one, and shown all at once: `rt_certify_begin`, `rt_certify` for
   each, and `rt_certify_end`. Until then, and if something goes wrong, the listener goes on with what it has. */
static ty_FN rt_certify(int64_t id, ct_text names, ct_text chain, ct_text key) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; (void)names; (void)chain; (void)key; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); struct ct_show *w = s ? s->next : NULL; if (!w) { r.e = ct_fail(CT_CLOSED); return r; }
#ifdef CT_JAVA_TLS
  if (names.len) { r.e = ct_fail(CT_T("this system can't choose a certificate by name")); return r; }
  ct_text p[2] = { chain, key }; void *ctx = NULL; ct_said made = ct_java_call(NULL, 'k', 2, p, &ctx); ct_java_note(&made); free(made.all); if (ctx) { ct_ctx_free(w->base); w->base = w->otherwise = ctx; } else r.e = ct_two("", ct_ssl_why("the certificate can't be used")); ct_ssl_forget();
#else
  void *ctx = ct_ssl_new(true), *k = NULL; int all = ctx ? ct_certificates(chain, ct_show_one, ctx) : -1;
  if (all < 1) r.e = all ? ct_two("the certificate can't be used: ", ct_ssl_why("it is damaged")) : ct_fail(CT_T("there is no certificate in the text"));
  else {
    void *b = key.len && key.len < 1 << 20 ? ct_ssl.BIO_new_mem_buf(key.p, (int)key.len) : NULL; if (b) { k = ct_ssl.PEM_read_bio_PrivateKey(b, NULL, ct_no_password, NULL); ct_ssl.BIO_free(b); }
    ct_ssl.ERR_clear_error(); if (!k) r.e = ct_fail(CT_T("the key of the certificate can't be read; it has to be without a password"));
    else if (ct_ssl.SSL_CTX_use_PrivateKey(ctx, k) != 1 || ct_ssl.SSL_CTX_check_private_key(ctx) != 1) r.e = ct_fail(CT_T("the key does not belong to the certificate"));
    if (k) ct_ssl.EVP_PKEY_free(k);
  }
  if (!r.e && names.len) {
    char *mine = malloc((size_t)names.len + 1); struct ct_face *more = mine ? realloc(w->faces, (size_t)(w->n + 1) * sizeof *more) : NULL; if (more) w->faces = more;
    if (!more) { free(mine); r.e = ct_fail(CT_T("there is no memory for another certificate")); }
    else {
      memcpy(mine, names.p, (size_t)names.len); mine[names.len] = 0;
      /* Browsers would refuse it, and nobody would know why. A star stands for one part of a name. */
      for (const char *at = mine; !r.e && *(at += strspn(at, " "));) { size_t n = strcspn(at, " "); char one[256]; if (n > 253) n = 253; memcpy(one, at, n); one[n] = 0; at += n; char shown[256]; memcpy(shown, one, n + 1); if (*one == '*') *one = 'x'; if (ct_ssl.X509_check_host(ct_ssl.SSL_CTX_get0_certificate(ctx), one, n, CT_NO_PARTIAL_WILDCARDS | CT_NEVER_SUBJECT, NULL) != 1) r.e = ct_two("the certificate is not for ", shown); }
      if (r.e) free(mine); else w->faces[w->n++] = (struct ct_face){ mine, ctx };
    }
  } else if (!r.e) { ct_ctx_free(w->otherwise); w->otherwise = ctx; }
  ct_ssl.ERR_clear_error(); if (r.e) ct_ctx_free(ctx);
#endif
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_certify_begin
static ty_FN rt_certify_begin(int64_t id) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if ((r.e = ct_ssl_ready())) return r;
  struct ct_show *w = calloc(1, sizeof *w); if (!w) { r.e = ct_fail(CT_T("there is no memory for certificates")); return r; } w->users = 1;
#ifndef CT_JAVA_TLS
  /* This one has no certificate. `ct_pick` gives every connection the one that fits. */
  w->base = ct_ssl_new(true); if (!w->base || !ct_ssl.SSL_CTX_callback_ctrl(w->base, CT_SET_ASKED, (void (*)(void))ct_pick) || !ct_ssl.SSL_CTX_ctrl(w->base, CT_SET_ASKED_WITH, 0, w)) { ct_show_drop(w); ct_ssl.ERR_clear_error(); r.e = ct_fail(CT_T("there is no memory for certificates")); return r; }
#endif
  pthread_mutex_lock(&ct_show_lock); bool taken = s->next; if (!taken) s->next = w; pthread_mutex_unlock(&ct_show_lock);
  if (taken) { ct_show_drop(w); r.e = ct_fail(CT_T("the certificates are being exchanged already")); }
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_certify_end
static bool rt_certify_end(int64_t id, bool good) {
#ifdef __wasm__
  (void)id; (void)good; return false;
#else
  ct_sock *s = ct_sock_of(id); if (!s) return false;
  pthread_mutex_lock(&ct_show_lock); struct ct_show *old = s->next; s->next = NULL; if (good && old) { struct ct_show *w = old; old = s->show; s->show = w; } pthread_mutex_unlock(&ct_show_lock); ct_show_drop(old); return good;
#endif
}
#endif
#ifdef CT_USE_rt_greet
/* Encrypts a connection that came in, if its listener has a certificate. */
static ty_FN rt_greet(int64_t id, int64_t listener) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; (void)listener; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id), *l = ct_sock_of(listener); if (!s || !l) { r.e = ct_fail(CT_CLOSED); return r; } pthread_mutex_lock(&ct_show_lock); struct ct_show *w = l->show; if (w) w->users++; pthread_mutex_unlock(&ct_show_lock); if (!w) return r;
  struct ct_tls *t = ct_tls_new((int)(id % CT_SOCKS), w->base); if (!t) { ct_show_drop(w); r.e = ct_two("this connection can't be encrypted: ", ct_ssl_why("there is no memory")); return r; } s->tls = t;
  int ok = ct_tls_agree(t, true); ct_show_drop(w); if (ok == 1) return r;
  r.e = ok == -2 ? ct_fail(CT_UNWANTED) : ct_two("no safe connection: ", ct_ssl_why(t->cut ? "the other side hung up" : "the connection broke")); ct_ssl_forget();
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_finish
static ty_FN rt_finish(int64_t id) {
  ty_FN r = { 0 };
#ifdef __wasm__
  (void)id; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_sock_of(id)) r.e = ct_fail(CT_CLOSED); else if (ct_socks[id % CT_SOCKS].tls) ct_tls_end(ct_socks[id % CT_SOCKS].tls, 0); else if (shutdown((int)(id % CT_SOCKS), SHUT_WR) && errno != ENOTCONN) r.e = ct_net_error(-1);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_close
/* `well`: the work ended without an error. If something came in that nobody read, closing at once would make the system
   throw away what was sent last. So the rest is read for a moment, and dropped. */
static bool rt_close(int64_t id, bool well) {
#ifndef __wasm__
  if (!ct_sock_of(id)) return false; int fd = (int)(id % CT_SOCKS);
  if (well) {
    char b[4096]; int64_t all = 0, until = ct_clock() + 1000; ssize_t n; if (ct_socks[fd].tls) ct_tls_end(ct_socks[fd].tls, until); shutdown(fd, SHUT_WR);
    while (all < 1 << 20 && (n = recv(fd, b, sizeof b, 0))) {
      if (n > 0) { all += n; continue; } if (errno == EINTR) continue;
      if ((errno != EAGAIN && errno != EWOULDBLOCK) || !all || ct_net_wait(fd, POLLIN, -1, until) != CT_READY) break;
    }
  }
  ct_shut(fd);
#endif
  (void)id; (void)well; return true;
}
#endif
