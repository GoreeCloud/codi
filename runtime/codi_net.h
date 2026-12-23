/* Connections, for programs that use `std.net`. Codi code holds a number that says which one it means. A number is never used
   twice, so one that is kept too long finds nothing, instead of somebody else's connection. Every wait ends when the result
   is no longer needed, or when a limit on time has passed. */
#define CT_CLOSED CT_T("this connection is closed")
#ifdef __wasm__
#define CT_NO_NET CT_T("connections are not available on the web target")
#else
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
#define CT_SOCKS 16384
#define CT_PIECE 65536
/* `below`: the one that this task opened before, plus one. `busy`: who is reading (1) and sending (2) at the moment. */
typedef struct { int64_t id; int below, busy; char *held; int64_t at, len, cap; } ct_sock;
static ct_sock ct_socks[CT_SOCKS]; static int64_t ct_serial;

static void ct_quiet(int fd) {
  fcntl(fd, F_SETFD, FD_CLOEXEC); fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK); int on = 1; (void)on;
#ifdef SO_NOSIGPIPE
  setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif
}
static int ct_socket(int family) {
#ifdef SOCK_CLOEXEC
  int fd = socket(family, SOCK_STREAM | SOCK_CLOEXEC, 0);
#else
  int fd = socket(family, SOCK_STREAM, 0);
#endif
  if (fd >= CT_SOCKS) { close(fd); errno = EMFILE; return -1; }
  if (fd >= 0) ct_quiet(fd);
  return fd;
}
/* From here on it belongs to the task that runs, and is closed at the latest when that ends. */
static int64_t ct_open(int fd) {
  int64_t id = __atomic_add_fetch(&ct_serial, 1, __ATOMIC_RELAXED) * CT_SOCKS + fd; ct_sock *s = &ct_socks[fd];
  /* Whoever had this place before is done with it. */
  (void)__atomic_load_n(&s->id, __ATOMIC_ACQUIRE); s->below = ct_opened; s->busy = 0; s->held = NULL; s->at = s->len = s->cap = 0; __atomic_store_n(&s->id, id, __ATOMIC_RELEASE); ct_opened = fd + 1; return id;
}
/* The place of a connection, or NULL if it is closed. */
static ct_sock *ct_sock_of(int64_t id) { ct_sock *s = id > 0 ? &ct_socks[id % CT_SOCKS] : NULL; return s && __atomic_load_n(&s->id, __ATOMIC_ACQUIRE) == id ? s : NULL; }
static void ct_shut(int fd) { ct_sock *s = &ct_socks[fd]; ct_opened = s->below; char *held = s->held; s->held = NULL; __atomic_store_n(&s->id, 0, __ATOMIC_RELEASE); close(fd); ct_free(held); }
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

#ifdef CT_USE_rt_connect
static ty_FI rt_connect(ct_text host, int64_t port) {
  ty_FI r = { 0 };
#ifdef __wasm__
  (void)host; (void)port; r.e = ct_fail(CT_NO_NET);
#else
  if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  struct addrinfo *all = NULL; if ((r.e = ct_look_up("can't reach ", host, port, false, &all))) return r;
  const char *why = "it has no address"; bool wanted = true;
  for (struct addrinfo *a = all; a && wanted; a = a->ai_next) {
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
  if (ct_sock_of(id) && !getpeername((int)(id % CT_SOCKS), (struct sockaddr *)&a, &n) && !getnameinfo((struct sockaddr *)&a, n, b, sizeof b, NULL, 0, NI_NUMERICHOST)) { char *p = strncmp(b, "::ffff:", 7) || !strchr(b, '.') ? b : b + 7; return ct_copy_text(p, (int64_t)strlen(p)); }
#endif
  (void)id; return CT_T("");
}
#endif

/* A program that serves is asked to stop with the usual signals. The first one is a request, and the second one ends it. */
#if defined(CT_USE_rt_watch) || defined(CT_USE_rt_accept)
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
  for (;;) {
    if (!ct_wanted()) return -2;
    ssize_t n = recv(fd, to, (size_t)room, 0); if (n >= 0) return n;
    if (errno == EINTR) continue; if (errno != EAGAIN && errno != EWOULDBLOCK) return -1;
    if (ct_net_wait(fd, POLLIN, -1, 0) == CT_NOT_WANTED) return -2;
  }
}
static bool ct_take(ct_sock *s, int what) { return !(__atomic_fetch_or(&s->busy, what, __ATOMIC_ACQUIRE) & what); }
static void ct_give(ct_sock *s, int what) { __atomic_fetch_and(&s->busy, ~what, __ATOMIC_RELEASE); }
static ct_text *ct_net_error(int64_t n) { return n == -2 ? ct_fail(CT_UNWANTED) : ct_os_fail(CT_T("the connection broke")); }
#define CT_READ_TWICE CT_T("two tasks read from this connection at the same time")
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
#ifdef CT_USE_rt_line
/* One line without its end, or an empty list when there are no more. */
static ty_FLT rt_line(int64_t id, int64_t most) {
  ty_FLT r = { 0 };
#ifdef __wasm__
  (void)id; (void)most; r.e = ct_fail(CT_NO_NET);
#else
  ct_sock *s = ct_sock_of(id); if (!s) { r.e = ct_fail(CT_CLOSED); return r; } if (most < 0) most = 0;
  if (!ct_take(s, 1)) { r.e = ct_fail(CT_READ_TWICE); return r; }
  for (int64_t seen = 0;;) {
    char *p = s->held + s->at, *end = s->len > seen ? memchr(p + seen, '\n', (size_t)(s->len - seen)) : NULL;
    if (end) {
      int64_t n = end - p, whole = n + 1; if (n && p[n - 1] == '\r') n--; if (n > most) goto large;
      push_LT(&r.v, ct_copy_text(p, n)); s->at += whole; s->len -= whole; if (!s->len) s->at = 0; break;
    }
    /* Room for the two characters at the end. */
    seen = s->len; if (seen > most + 1 || seen - 1 > most) { large:; ct_text m = ct_number(most), w[3] = { CT_T("a line is longer than "), m, CT_T(" bytes") }; r.e = ct_fail(ct_cat(3, w)); drop_T(&m); break; }
    if (s->at) { memmove(s->held, s->held + s->at, (size_t)s->len); s->at = 0; }
    if (s->cap - s->len < 4096) { int64_t cap = s->cap ? s->cap * 2 : 8192; char *b = ct_alloc(cap); if (s->len) memcpy(b, s->held, (size_t)s->len); ct_free(s->held); s->held = b; s->cap = cap; }
    int64_t n = ct_fetch((int)(id % CT_SOCKS), s->held + s->len, s->cap - s->len);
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
    ssize_t n = send(fd, data.p + at, (size_t)(data.len - at), MSG_NOSIGNAL); if (n >= 0) { at += n; continue; }
    if (errno == EINTR) continue; if (errno != EAGAIN && errno != EWOULDBLOCK) { r.e = ct_net_error(-1); break; }
    if (ct_net_wait(fd, POLLOUT, -1, 0) == CT_NOT_WANTED) { r.e = ct_net_error(-2); break; }
  }
  ct_give(s, 2);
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
  if (!ct_sock_of(id)) r.e = ct_fail(CT_CLOSED); else if (shutdown((int)(id % CT_SOCKS), SHUT_WR) && errno != ENOTCONN) r.e = ct_net_error(-1);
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
    char b[4096]; int64_t all = 0, until = ct_clock() + 1000; ssize_t n; shutdown(fd, SHUT_WR);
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
