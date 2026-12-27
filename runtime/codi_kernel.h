/* Network settings of this computer, for `std.wireguard`. A question goes to the kernel through a socket of its own, and what
   it answers comes back as bytes, which Codi code reads. Only Linux has this. */
#ifdef CT_USE_rt_kernel
#if defined(__linux__) && !defined(__wasm__)
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "std.wireguard writes numbers the way that x86 and ARM processors do"
#endif
#include <linux/netlink.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#define CT_ANSWER 262144
#define CT_ANSWERS 16777216
static void ct_wipe(void *p, int64_t n) { for (volatile unsigned char *v = p; n-- > 0;) *v++ = 0; }
/* The kernel answers with the private key of a WireGuard interface (3), and in its list of peers (8) with the key that each one
   shares with it (2). They are wiped, so that they can't end up in ordinary text. `level`: 0 in the interface, 1 in the list,
   2 in a peer. */
static void ct_hide_keys(char *p, int64_t n, int level) {
  while (n >= 4) {
    uint16_t len, kind; memcpy(&len, p, 2); memcpy(&kind, p + 2, 2); kind &= 0x3FFF; if (len < 4 || len > n) return;
    if ((level == 0 && kind == 3) || (level == 2 && kind == 2)) ct_wipe(p + 4, len - 4);
    else if ((level == 0 && kind == 8) || level == 1) ct_hide_keys(p + 4, len - 4, level + 1);
    int64_t step = (len + 3) & ~3; if (step > n) return; p += step; n -= step;
  }
}
/* Sends one question and gives the answers to it. `key` goes over the zeros that `ask` has at `hole`, and is wiped afterwards. */
static ty_FLT rt_kernel(int64_t protocol, ct_text ask, int64_t hole, ct_text key) {
  ty_FLT r = { 0 }; struct sockaddr_nl to = { .nl_family = AF_NETLINK }; int64_t total = 0; bool done = false;
  if (ask.len < 16 || ask.len > CT_ANSWER || hole < 0 || key.len > ask.len || hole > ask.len - key.len) { r.e = ct_fail(CT_T("this question to the system has the wrong size")); return r; }
  int fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, (int)protocol); if (fd < 0) { r.e = ct_os_fail(CT_T("asking the system")); return r; }
  char *b = ct_alloc(CT_ANSWER); memcpy(b, ask.p, (size_t)ask.len);
  /* Byte by byte: `memcpy` would leave the key in registers, and the system saves those on the stack when it looks up `sendto`. */
  for (int64_t i = 0; i < key.len; i++) ((volatile char *)b)[hole + i] = key.p[i];
  ssize_t n; do n = sendto(fd, b, (size_t)ask.len, 0, (struct sockaddr *)&to, sizeof to); while (n < 0 && errno == EINTR);
  int why = errno; ct_wipe(b, ask.len); if (n != (ssize_t)ask.len) { errno = why; r.e = ct_os_fail(CT_T("asking the system")); done = true; }
  while (!done) {
    struct pollfd w = { fd, POLLIN, 0 }; int k = poll(&w, 1, 5000); if (k < 0 && errno == EINTR) continue;
    if (k <= 0) { r.e = ct_fail(CT_T("the system did not answer")); break; }
    struct sockaddr_nl from = { 0 }; struct iovec v = { b, CT_ANSWER }; struct msghdr m = { .msg_name = &from, .msg_namelen = sizeof from, .msg_iov = &v, .msg_iovlen = 1 };
    n = recvmsg(fd, &m, 0); if (n < 0) { if (errno == EINTR) continue; r.e = ct_os_fail(CT_T("asking the system")); break; }
    /* Programs can send to this socket too. Only the kernel has the number 0. */
    if (m.msg_namelen != sizeof from || from.nl_pid) { ct_wipe(b, n); continue; }
    if ((m.msg_flags & MSG_TRUNC) || (total += n) > CT_ANSWERS) { r.e = ct_fail(CT_T("the answer of the system is too long")); ct_wipe(b, CT_ANSWER); break; }
    for (int64_t at = 0; !done && !r.e && at < n;) {
      struct nlmsghdr h; if (n - at < (int64_t)sizeof h) { r.e = ct_fail(CT_T("the answer of the system is damaged")); break; }
      memcpy(&h, b + at, sizeof h); if (h.nlmsg_len < sizeof h || h.nlmsg_len > n - at) { r.e = ct_fail(CT_T("the answer of the system is damaged")); break; }
      if (h.nlmsg_type == NLMSG_ERROR || h.nlmsg_type == NLMSG_DONE) {
        int32_t e = 0; if (h.nlmsg_len >= sizeof h + 4) memcpy(&e, b + at + sizeof h, 4); done = true;
        if (e == -EPERM || e == -EACCES) r.e = ct_fail(CT_T("this program is not allowed to change network settings"));
        else if (e < 0 && e > -4096) { const char *s = strerror(-e); r.e = ct_fail(ct_copy_text(s, (int64_t)strlen(s))); }
      } else if (h.nlmsg_flags & NLM_F_DUMP_INTR) r.e = ct_fail(CT_T("the settings changed while they were read"));
      else if (h.nlmsg_type >= NLMSG_MIN_TYPE) {
        if (protocol == NETLINK_GENERIC && h.nlmsg_len > 20) ct_hide_keys(b + at + 20, h.nlmsg_len - 20, 0);
        push_LT(&r.v, ct_copy_text(b + at + sizeof h, h.nlmsg_len - (int64_t)sizeof h));
      }
      at += (h.nlmsg_len + 3) & ~3u;
    }
    ct_wipe(b, n);
  }
  ct_free(b); close(fd); return r;
}
#else
static ty_FLT rt_kernel(int64_t protocol, ct_text ask, int64_t hole, ct_text key) { ty_FLT r = { 0 }; (void)protocol; (void)ask; (void)hole; (void)key; r.e = ct_fail(CT_T("network settings can only be changed on Linux")); return r; }
#endif
#endif
