/* Connections between programs on this computer, through a file. It comes after `codi_net.h`, which reads, sends and closes. Linux
   says which user is on the other side, and Codi code decides who is let in. */
#ifndef __wasm__
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/un.h>
#endif
#if !defined(__wasm__) && !defined(__linux__)
#define CT_NO_LOCAL CT_T("connections through a file are only available on Linux")
#elif defined(__wasm__)
#define CT_NO_LOCAL CT_NO_NET
#endif
#if !defined(CT_NO_LOCAL) && (defined(CT_USE_rt_local_connect) || defined(CT_USE_rt_local_listen))
static ct_text *ct_say_local(const char *what, ct_text path, const char *why) {
  ct_text p[4] = { { what, (int64_t)strlen(what), 0 }, path, CT_T(": "), { why, (int64_t)strlen(why), 0 } }; return ct_fail(ct_cat(4, p));
}
static const char *ct_local_name(ct_text path, struct sockaddr_un *a) {
  memset(a, 0, sizeof *a); a->sun_family = AF_UNIX; if (!path.len || memchr(path.p, 0, (size_t)path.len)) return "this is not a path";
  if (path.len >= (int64_t)sizeof a->sun_path) return "the system allows only 107 bytes for this path"; memcpy(a->sun_path, path.p, (size_t)path.len); return NULL;
}
#endif
#ifdef CT_USE_rt_local_connect
static ty_FI rt_local_connect(ct_text path) {
  ty_FI r = { 0 };
#ifdef CT_NO_LOCAL
  (void)path; r.e = ct_fail(CT_NO_LOCAL);
#else
  if (!ct_wanted()) { r.e = ct_fail(CT_UNWANTED); return r; }
  struct sockaddr_un a; const char *why = ct_local_name(path, &a); int fd = -1;
  if (!why && (fd = ct_socket(AF_UNIX)) < 0) why = strerror(errno);
  while (!why && connect(fd, (struct sockaddr *)&a, sizeof a)) {
    if (errno == EINTR) continue; if (errno == EISCONN) break; if (errno != EAGAIN) { why = strerror(errno); break; }
    /* Many are waiting to be let in already, and the system does not say when there is room. */
    if (ct_net_wait(-1, 0, -1, ct_clock() + 10) == CT_NOT_WANTED) { close(fd); r.e = ct_fail(CT_UNWANTED); return r; }
  }
  if (why) { if (fd >= 0) close(fd); r.e = ct_say_local("can't reach ", path, why); } else r.v = ct_open(fd);
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_local_listen
#ifndef CT_NO_LOCAL
#ifndef O_PATH
#define O_PATH 010000000
#endif
/* Makes sure that the place is free, and stays ours. The lock file next to it is what counts: the system lets go of it when a program
   ends, however that happens, so a file that a crash left behind is told apart from one that is in use. */
static const char *ct_local_claim(const char *name, const struct sockaddr_un *a, int *lock) {
  char t[sizeof a->sun_path + 8]; struct stat st; snprintf(t, sizeof t, "%s", name); char *cut = strrchr(t, '/'); if (!cut) strcpy(t, "."); else cut[cut == t] = 0;
  /* Whoever can change the folder can put something else in place of the file. In a folder such as /tmp, only the owner of a file can. */
  if (stat(t, &st)) return strerror(errno);
  if ((st.st_uid && st.st_uid != geteuid()) || ((st.st_mode & 022) && !(st.st_mode & S_ISVTX))) return "other users can change the folder that it is in";
  snprintf(t, sizeof t, "%s.lock", name); int l = open(t, O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK, 0600); if (l < 0) return strerror(errno);
  const char *why = NULL; int fd = -1;
  if (fstat(l, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid()) why = "its lock file is not ours";
  else if (flock(l, LOCK_EX | LOCK_NB)) why = errno == EWOULDBLOCK ? "another program is serving there" : strerror(errno);
  else if (lstat(name, &st)) why = errno == ENOENT ? NULL : strerror(errno);
  else if (!S_ISSOCK(st.st_mode) || st.st_uid != geteuid()) why = "there is something else already";
  /* A program that is not in Codi may serve there without the lock. */
  else if ((fd = ct_socket(AF_UNIX)) < 0) why = strerror(errno);
  else if (!connect(fd, (const struct sockaddr *)a, sizeof *a) || errno == EAGAIN) why = "another program is serving there";
  else if (errno != ECONNREFUSED) why = errno == EPROTOTYPE ? "there is something else already" : strerror(errno);
  else if (unlink(name)) why = strerror(errno);
  if (fd >= 0) close(fd); if (why) close(l); else *lock = l; return why;
}
/* Gives the file exactly these rights, through a handle, so that nothing else can be meant by its name. */
static const char *ct_local_rights(const char *name, mode_t rights) {
  struct stat st; char t[40]; int h = open(name, O_PATH | O_NOFOLLOW | O_CLOEXEC); if (h < 0) return strerror(errno); snprintf(t, sizeof t, "/proc/self/fd/%d", h);
  const char *why = fstat(h, &st) ? strerror(errno) : !S_ISSOCK(st.st_mode) || st.st_uid != geteuid() ? "somebody else has changed it" : NULL;
  if (!why && (st.st_mode & 0777) != rights && (chmod(t, rights) || fstat(h, &st))) why = strerror(errno);
  if (!why && (st.st_mode & 0777) != rights) why = "the system does not give the file the rights that it needs"; close(h); return why;
}
#endif
/* `others`: programs of other users may knock. Whether they are let in is decided after that. */
static ty_FI rt_local_listen(ct_text path, bool others) {
  ty_FI r = { 0 };
#ifdef CT_NO_LOCAL
  (void)path; (void)others; r.e = ct_fail(CT_NO_LOCAL);
#else
  struct sockaddr_un a; int lock = -1, fd = -1; bool made = false; const char *why = ct_local_name(path, &a); mode_t rights = others ? 0666 : 0600; char *name = NULL;
  if (!why) why = ct_local_claim(a.sun_path, &a, &lock);
  if (!why && ((fd = ct_socket(AF_UNIX)) < 0 || !(name = strdup(a.sun_path)))) why = strerror(errno);
  /* The file gets these rights when it is made, less what the system takes away. Nobody can knock before `listen`. */
  if (!why && (fchmod(fd, rights) || !(made = !bind(fd, (struct sockaddr *)&a, sizeof a)))) why = strerror(errno);
  if (!why) why = ct_local_rights(a.sun_path, rights);
  if (!why && listen(fd, SOMAXCONN)) why = strerror(errno);
  if (why) { r.e = ct_say_local("can't listen on ", path, why); if (made) unlink(a.sun_path); if (fd >= 0) close(fd); if (lock >= 0) close(lock); free(name); return r; }
  r.v = ct_open(fd); ct_socks[fd].file = name; ct_socks[fd].lock = lock;
#endif
  return r;
}
#endif
#ifdef CT_USE_rt_local_accept
static ty_FI rt_local_accept(int64_t id, bool stops) { return rt_accept(id, stops); }
#endif
#ifdef CT_USE_rt_local_watch
static bool rt_local_watch(bool start) { return rt_watch(start); }
#endif
#ifdef CT_USE_rt_local_user
/* The user on the other side, as the system wrote it down when the connection was made. -1 if there is none. The number 65534 stands for
   all users that the system can't name here, such as those of another container, so it is nobody in particular. */
static int64_t rt_local_user(int64_t id) {
#ifndef CT_NO_LOCAL
#ifndef SO_PEERCRED
#define SO_PEERCRED 17
#endif
  struct { int32_t process; uint32_t user, group; } who = { 0, UINT32_MAX, 0 }; socklen_t n = sizeof who;
  if (ct_sock_of(id) && !getsockopt((int)(id % CT_SOCKS), SOL_SOCKET, SO_PEERCRED, &who, &n) && n == sizeof who && who.user != UINT32_MAX && who.user != 65534) return who.user;
#endif
  (void)id; return -1;
}
#endif
#ifdef CT_USE_rt_local_me
static int64_t rt_local_me(void) {
#ifndef __wasm__
  return geteuid();
#else
  return -1;
#endif
}
#endif
