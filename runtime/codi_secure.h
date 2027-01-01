/* Random values, passwords and signatures. None of the cryptography is Codi's own: random values come from the system, Argon2
   from its reference implementation (third_party/argon2), and signatures, sealing and outdated methods from the
   system's OpenSSL 3. */
#ifdef CT_USE_rt_secret_len
static int64_t rt_secret_len(ct_text t) { return t.len; }
#endif
#ifdef CT_USE_rt_random
#ifndef __wasm__
#include <fcntl.h>
#include <sys/syscall.h>
#include <unistd.h>
#endif
/* Nobody can guess these, also not from others that came before. There is no way to go on without them. */
static ct_text rt_random(int64_t n) {
  if (n < 0) ct_trap("there can't be less than no random bytes", 0);
  ct_text t = ct_new_text(n, n); char *to = t.o->d;
#ifdef __wasm__
  /* The page gives 52 random bits at a time, from the browser's own source for keys. */
  for (int64_t i = 0; i < n;) { uint64_t r = (uint64_t)ct_host_seed(); for (int k = 0; k < 6 && i < n; k++, i++) { to[i] = (char)r; r >>= 8; } }
#else
  int fd = -1;
  for (int64_t i = 0; i < n;) {
    size_t want = n - i < 1 << 20 ? (size_t)(n - i) : 1 << 20; ssize_t k = -1; errno = ENOSYS;
#ifdef SYS_getrandom
    if (fd < 0) k = syscall(SYS_getrandom, to + i, want, 0);
#endif
    if (k < 0 && errno == ENOSYS && fd < 0) { fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC); if (fd < 0) ct_trap("this system gives no random values", 0); }
    if (k < 0 && fd >= 0) k = read(fd, to + i, want);
    if (k > 0) i += k; else if (!k || errno != EINTR) ct_trap("this system gives no random values", 0);
  }
  if (fd >= 0) close(fd);
#endif
  return t;
}
#endif

#if defined(CT_USE_rt_password_hash) || defined(CT_USE_rt_password_check)
#ifdef __wasm__
#ifdef CT_USE_rt_password_hash
static ty_FT rt_password_hash(ct_text password, ct_text salt, int64_t memory, int64_t rounds) { ty_FT r = { 0 }; (void)password; (void)salt; (void)memory; (void)rounds; r.e = ct_fail(CT_T("passwords can't be hashed on the web target")); return r; }
#endif
#ifdef CT_USE_rt_password_check
static ty_FB rt_password_check(ct_text password, ct_text hash) { ty_FB r = { 0 }; (void)password; (void)hash; r.e = ct_fail(CT_T("passwords can't be checked on the web target")); return r; }
#endif
#else
extern int argon2id_hash_encoded(uint32_t rounds, uint32_t memory, uint32_t lanes, const void *password, size_t password_len, const void *salt, size_t salt_len, size_t hash_len, char *to, size_t room);
extern int argon2id_verify(const char *hash, const void *password, size_t len);
#define CT_ARGON_MATCH 0
#define CT_ARGON_NO_MEMORY -22
#define CT_ARGON_WRONG -35
/* Each one takes a lot of memory, so only two are at work at the same time. The others wait, unless nobody wants them any more. */
#ifdef CT_TASKS
static int ct_argon_busy;
static bool ct_argon_enter(void) {
  for (;;) {
    if (!ct_wanted()) return false; int n = __atomic_load_n(&ct_argon_busy, __ATOMIC_RELAXED); if (n < 2 && __atomic_compare_exchange_n(&ct_argon_busy, &n, n + 1, false, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) return true;
    struct timespec t = { 0, 2000000L }; nanosleep(&t, NULL);
  }
}
static void ct_argon_leave(void) { __atomic_sub_fetch(&ct_argon_busy, 1, __ATOMIC_RELEASE); }
#define CT_ARGON_UNWANTED CT_UNWANTED
#else
#define ct_argon_enter() true
#define ct_argon_leave() ((void)0)
#define CT_ARGON_UNWANTED CT_T("")
#endif
#ifdef CT_USE_rt_password_hash
static ty_FT rt_password_hash(ct_text password, ct_text salt, int64_t memory, int64_t rounds) {
  ty_FT r = { 0 }; char out[256]; if (!ct_argon_enter()) { r.e = ct_fail(CT_ARGON_UNWANTED); return r; }
  int code = argon2id_hash_encoded((uint32_t)rounds, (uint32_t)memory, 1, password.p, (size_t)password.len, salt.p, (size_t)salt.len, 32, out, sizeof out); ct_argon_leave();
  if (code) r.e = ct_fail(code == CT_ARGON_NO_MEMORY ? CT_T("there is not enough memory to hash a password") : CT_T("this password can't be hashed")); else r.v = ct_copy_text(out, (int64_t)strlen(out)); return r;
}
#endif
#ifdef CT_USE_rt_password_check
/* `std.passwords` has made sure that the hash asks for a sensible amount of work. */
static ty_FB rt_password_check(ct_text password, ct_text hash) {
  ty_FB r = { 0 }; char *h = malloc((size_t)hash.len + 1); if (!h) { r.e = ct_fail(CT_T("out of memory")); return r; } memcpy(h, hash.p, (size_t)hash.len); h[hash.len] = 0;
  if (!ct_argon_enter()) { free(h); r.e = ct_fail(CT_ARGON_UNWANTED); return r; }
  int code = argon2id_verify(h, password.len ? password.p : "", (size_t)password.len); ct_argon_leave(); free(h);
  if (code == CT_ARGON_MATCH) r.v = true; else if (code != CT_ARGON_WRONG) r.e = ct_fail(code == CT_ARGON_NO_MEMORY ? CT_T("there is not enough memory to check a password") : CT_T("this is not a hash that `passwords.hash` made")); return r;
}
#endif
#endif
#endif

#if defined(CT_USE_rt_key_new) || defined(CT_USE_rt_key_kind) || defined(CT_USE_rt_key_public) || defined(CT_USE_rt_key_opens) || defined(CT_USE_rt_sign) || defined(CT_USE_rt_signed)
/* Kinds of keys, as `std.signatures` numbers them. */
enum { CT_KEY_ES256, CT_KEY_RS256, CT_KEY_ED25519, CT_KEY_OTHER, CT_KEY_WEAK };
#if defined(__wasm__) || defined(__ANDROID__)
#ifdef __wasm__
#define CT_NO_KEYS CT_T("signatures are not available on the web target")
#else
#define CT_NO_KEYS CT_T("signatures are not available on Android yet")
#endif
#define CT_NO_KEY(type, name, args) static type name args { type r = { 0 }; r.e = ct_fail(CT_NO_KEYS); return r; }
#ifdef CT_USE_rt_key_new
CT_NO_KEY(ty_FT, rt_key_new, (int64_t kind))
#endif
#ifdef CT_USE_rt_key_kind
CT_NO_KEY(ty_FI, rt_key_kind, (ct_text pem))
#endif
#ifdef CT_USE_rt_key_public
CT_NO_KEY(ty_FT, rt_key_public, (ct_text pem))
#endif
#ifdef CT_USE_rt_key_opens
CT_NO_KEY(ty_FI, rt_key_opens, (ct_text der))
#endif
#ifdef CT_USE_rt_sign
CT_NO_KEY(ty_FT, rt_sign, (ct_text pem, int64_t kind, ct_text data))
#endif
#ifdef CT_USE_rt_signed
static bool rt_signed(ct_text der, int64_t kind, ct_text data, ct_text signature) { (void)der; (void)kind; (void)data; (void)signature; return false; }
#endif
#else
#include <dlfcn.h>
#include <pthread.h>
/* What is used of OpenSSL, by its own names. `tests/signatures/openssl.c` compares this with its header files. */
#define CT_SIGN_LIST(X) \
  X(void *, BIO_new, (const void *)) X(const void *, BIO_s_mem, (void)) X(void *, BIO_new_mem_buf, (const void *, int)) X(int, BIO_free, (void *)) X(long, BIO_ctrl, (void *, int, long, void *)) \
  X(void *, PEM_read_bio_PrivateKey, (void *, void **, int (*)(char *, int, int, void *), void *)) X(int, PEM_write_bio_PKCS8PrivateKey, (void *, const void *, const void *, const char *, int, int (*)(char *, int, int, void *), void *)) \
  X(void *, d2i_PUBKEY, (void **, const unsigned char **, long)) X(int, i2d_PUBKEY, (const void *, unsigned char **)) X(void *, EVP_PKEY_Q_keygen, (void *, const char *, const char *, ...)) X(void, EVP_PKEY_free, (void *)) \
  X(int, EVP_PKEY_is_a, (const void *, const char *)) X(int, EVP_PKEY_get_bits, (const void *)) X(int, EVP_PKEY_get_group_name, (const void *, char *, size_t, size_t *)) X(void *, EVP_MD_CTX_new, (void)) X(void, EVP_MD_CTX_free, (void *)) \
  X(const void *, EVP_sha256, (void)) X(int, EVP_DigestSignInit, (void *, void **, const void *, void *, void *)) X(int, EVP_DigestSign, (void *, unsigned char *, size_t *, const unsigned char *, size_t)) \
  X(int, EVP_DigestVerifyInit, (void *, void **, const void *, void *, void *)) X(int, EVP_DigestVerify, (void *, const unsigned char *, size_t, const unsigned char *, size_t)) \
  X(void, OPENSSL_cleanse, (void *, size_t)) X(void, ERR_clear_error, (void))
enum { CT_MEM_INFO = 3 };
#define CT_ONE(ret, name, args) ret (*name) args;
static struct { CT_SIGN_LIST(CT_ONE) } ct_sig;
#undef CT_ONE
static pthread_once_t ct_sig_once = PTHREAD_ONCE_INIT; static bool ct_sig_there;
static void ct_sig_open(void) {
  void *c = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL); if (!c) return;
#define CT_ONE(ret, name, args) if (!(*(void **)&ct_sig.name = dlsym(c, #name))) return;
  CT_SIGN_LIST(CT_ONE)
#undef CT_ONE
  ct_sig_there = true;
}
static ct_text *ct_sig_ready(void) { pthread_once(&ct_sig_once, ct_sig_open); return ct_sig_there ? NULL : ct_fail(CT_T("this system has no OpenSSL 3, which signatures need")); }
static int ct_sig_no_password(char *to, int room, int writing, void *p) { (void)to; (void)room; (void)writing; (void)p; return -1; }
static int64_t ct_key_kind(const void *k) {
  char name[32] = ""; size_t n = 0; int bits = ct_sig.EVP_PKEY_get_bits(k);
  if (ct_sig.EVP_PKEY_is_a(k, "ED25519")) return CT_KEY_ED25519; if (ct_sig.EVP_PKEY_is_a(k, "RSA")) return bits < 2048 ? CT_KEY_WEAK : bits > 8192 ? CT_KEY_OTHER : CT_KEY_RS256;
  return ct_sig.EVP_PKEY_is_a(k, "EC") && ct_sig.EVP_PKEY_get_group_name(k, name, sizeof name, &n) == 1 && !strcmp(name, "prime256v1") ? CT_KEY_ES256 : CT_KEY_OTHER;
}
static void *ct_key_private(ct_text pem) {
  void *b = pem.len && pem.len < 65536 ? ct_sig.BIO_new_mem_buf(pem.p, (int)pem.len) : NULL, *k = b ? ct_sig.PEM_read_bio_PrivateKey(b, NULL, ct_sig_no_password, NULL) : NULL; if (b) ct_sig.BIO_free(b); ct_sig.ERR_clear_error(); return k;
}
/* All of it has to be the key. */
static void *ct_key_der(ct_text der) { const unsigned char *p = (const unsigned char *)der.p; void *k = der.len && der.len < 65536 ? ct_sig.d2i_PUBKEY(NULL, &p, (long)der.len) : NULL; if (k && p != (const unsigned char *)der.p + der.len) { ct_sig.EVP_PKEY_free(k); k = NULL; } ct_sig.ERR_clear_error(); return k; }
#ifdef CT_USE_rt_key_new
static ty_FT rt_key_new(int64_t kind) {
  ty_FT r = { 0 }; if ((r.e = ct_sig_ready())) return r;
  void *k = kind == CT_KEY_RS256 ? ct_sig.EVP_PKEY_Q_keygen(NULL, NULL, "RSA", (size_t)3072) : kind == CT_KEY_ES256 ? ct_sig.EVP_PKEY_Q_keygen(NULL, NULL, "EC", "P-256") : ct_sig.EVP_PKEY_Q_keygen(NULL, NULL, "ED25519"), *b = ct_sig.BIO_new(ct_sig.BIO_s_mem()); char *p = NULL; long n = 0;
  if (k && b && ct_sig.PEM_write_bio_PKCS8PrivateKey(b, k, NULL, NULL, 0, NULL, NULL) == 1) n = ct_sig.BIO_ctrl(b, CT_MEM_INFO, 0, &p);
  if (n > 0 && p) { r.v = ct_copy_text(p, n); ct_sig.OPENSSL_cleanse(p, (size_t)n); } else r.e = ct_fail(CT_T("OpenSSL could not make a key"));
  if (b) ct_sig.BIO_free(b); if (k) ct_sig.EVP_PKEY_free(k); ct_sig.ERR_clear_error(); return r;
}
#endif
#ifdef CT_USE_rt_key_kind
static ty_FI rt_key_kind(ct_text pem) {
  ty_FI r = { 0 }; if ((r.e = ct_sig_ready())) return r; void *k = ct_key_private(pem);
  if (k) { r.v = ct_key_kind(k); ct_sig.EVP_PKEY_free(k); } else r.e = ct_fail(CT_T("this is not a private key in PEM form, or it is locked with a password")); return r;
}
#endif
#ifdef CT_USE_rt_key_public
static ty_FT rt_key_public(ct_text pem) {
  ty_FT r = { 0 }; if ((r.e = ct_sig_ready())) return r; void *k = ct_key_private(pem); unsigned char out[4096], *p = out; int n = k ? ct_sig.i2d_PUBKEY(k, NULL) : 0;
  if (n > 0 && n <= (int)sizeof out && ct_sig.i2d_PUBKEY(k, &p) == n) r.v = ct_copy_text((char *)out, n); else r.e = ct_fail(CT_T("this key has no public part")); if (k) ct_sig.EVP_PKEY_free(k); ct_sig.ERR_clear_error(); return r;
}
#endif
#ifdef CT_USE_rt_key_opens
static ty_FI rt_key_opens(ct_text der) {
  ty_FI r = { 0 }; if ((r.e = ct_sig_ready())) return r; void *k = ct_key_der(der); if (k) { r.v = ct_key_kind(k); ct_sig.EVP_PKEY_free(k); } else r.e = ct_fail(CT_T("this is not a public key")); return r;
}
#endif
#ifdef CT_USE_rt_sign
static ty_FT rt_sign(ct_text pem, int64_t kind, ct_text data) {
  ty_FT r = { 0 }; if ((r.e = ct_sig_ready())) return r; void *k = ct_key_private(pem), *m = ct_sig.EVP_MD_CTX_new(); unsigned char out[1024]; size_t n = sizeof out; const unsigned char *d = (const unsigned char *)(data.len ? data.p : "");
  if (k && m && ct_key_kind(k) == kind && ct_sig.EVP_DigestSignInit(m, NULL, kind == CT_KEY_ED25519 ? NULL : ct_sig.EVP_sha256(), NULL, k) == 1 && ct_sig.EVP_DigestSign(m, out, &n, d, (size_t)data.len) == 1) r.v = ct_copy_text((char *)out, (int64_t)n);
  else r.e = ct_fail(CT_T("OpenSSL could not sign with this key")); if (m) ct_sig.EVP_MD_CTX_free(m); if (k) ct_sig.EVP_PKEY_free(k); ct_sig.ERR_clear_error(); return r;
}
#endif
#ifdef CT_USE_rt_signed
/* Only a signature that OpenSSL calls right is right. Everything else is not, whatever the reason. */
static bool rt_signed(ct_text der, int64_t kind, ct_text data, ct_text signature) {
  ct_text *e = ct_sig_ready(); if (e) { drop_T(e); ct_free(e); return false; }
  void *k = ct_key_der(der), *m = ct_sig.EVP_MD_CTX_new(); const unsigned char *d = (const unsigned char *)(data.len ? data.p : "");
  bool good = k && m && signature.len > 0 && signature.len <= 1024 && ct_key_kind(k) == kind && ct_sig.EVP_DigestVerifyInit(m, NULL, kind == CT_KEY_ED25519 ? NULL : ct_sig.EVP_sha256(), NULL, k) == 1
    && ct_sig.EVP_DigestVerify(m, (const unsigned char *)signature.p, (size_t)signature.len, d, (size_t)data.len) == 1;
  if (m) ct_sig.EVP_MD_CTX_free(m); if (k) ct_sig.EVP_PKEY_free(k); ct_sig.ERR_clear_error(); return good;
}
#endif
#endif
#endif

#if defined(CT_USE_rt_seal_key) || defined(CT_USE_rt_seal) || defined(CT_USE_rt_unseal)
#define CT_SEAL_KEY 32
#define CT_SEAL_ONCE 12
#define CT_SEAL_TAG 16
/* The key as `std.sealing` writes it: 43 signs of base64url. How long this takes does not depend on the key. */
static bool ct_seal_read(ct_text key, unsigned char *to) {
  int64_t bad = key.len != 43; uint32_t have = 0; int bits = 0, at = 0; if (bad) return false;
  for (int i = 0; i < 43; i++) {
    int c = (unsigned char)key.p[i], v = -1;
#define CT_SPAN(from, till, first) v += (((from) - 1 - c) & (c - (till) - 1)) >> 8 & (c - (from) + (first) + 1);
    CT_SPAN('A', 'Z', 0) CT_SPAN('a', 'z', 26) CT_SPAN('0', '9', 52) CT_SPAN('-', '-', 62) CT_SPAN('_', '_', 63)
#undef CT_SPAN
    bad |= v < 0; have = have << 6 | ((uint32_t)v & 63); bits += 6; if (bits >= 8) { bits -= 8; to[at++] = (unsigned char)(have >> bits); }
  }
  return !(bad | (have & 3));
}
#ifdef CT_USE_rt_seal_key
static ty_FI rt_seal_key(ct_text key) { ty_FI r = { 0 }; unsigned char k[CT_SEAL_KEY]; if (!ct_seal_read(key, k)) r.e = ct_fail(CT_T("this is not a key that `sealing.new_key` made")); for (volatile unsigned char *p = k; p < k + sizeof k; p++) *p = 0; return r; }
#endif
#if defined(CT_USE_rt_seal) || defined(CT_USE_rt_unseal)
#if defined(__wasm__) || defined(__ANDROID__)
#ifdef __wasm__
#define CT_NO_SEAL CT_T("sealing is not available on the web target")
#else
#define CT_NO_SEAL CT_T("sealing is not available on Android yet")
#endif
#ifdef CT_USE_rt_seal
static ty_FT rt_seal(ct_text key, ct_text once, ct_text data, ct_text about) { ty_FT r = { 0 }; (void)key; (void)once; (void)data; (void)about; r.e = ct_fail(CT_NO_SEAL); return r; }
#endif
#ifdef CT_USE_rt_unseal
static ty_FT rt_unseal(ct_text key, ct_text once, ct_text data, ct_text about) { ty_FT r = { 0 }; (void)key; (void)once; (void)data; (void)about; r.e = ct_fail(CT_NO_SEAL); return r; }
#endif
#else
#include <dlfcn.h>
#include <pthread.h>
/* What is used of OpenSSL, by its own names. `tests/secure/openssl.c` compares this with its header files. */
#define CT_SEAL_LIST(X) \
  X(void *, EVP_CIPHER_CTX_new, (void)) X(void, EVP_CIPHER_CTX_free, (void *)) X(const void *, EVP_aes_256_gcm, (void)) X(int, EVP_CIPHER_CTX_ctrl, (void *, int, int, void *)) \
  X(int, EVP_CipherInit_ex, (void *, const void *, void *, const unsigned char *, const unsigned char *, int)) X(int, EVP_CipherUpdate, (void *, unsigned char *, int *, const unsigned char *, int)) X(int, EVP_CipherFinal_ex, (void *, unsigned char *, int *)) \
  X(void, OPENSSL_cleanse, (void *, size_t)) X(void, ERR_clear_error, (void))
enum { CT_TAG_GET = 0x10, CT_TAG_SET = 0x11 };
#define CT_ONE(ret, name, args) ret (*name) args;
static struct { CT_SEAL_LIST(CT_ONE) } ct_sea;
#undef CT_ONE
static pthread_once_t ct_sea_once = PTHREAD_ONCE_INIT; static bool ct_sea_there;
static void ct_sea_open(void) {
  void *c = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL); if (!c) return;
#define CT_ONE(ret, name, args) if (!(*(void **)&ct_sea.name = dlsym(c, #name))) return;
  CT_SEAL_LIST(CT_ONE)
#undef CT_ONE
  ct_sea_there = true;
}
/* OpenSSL counts with `int`, so long data goes in pieces. */
static bool ct_seal_feed(void *x, unsigned char *to, ct_text t) {
  for (int64_t i = 0; i < t.len;) { int n = t.len - i < 1 << 30 ? (int)(t.len - i) : 1 << 30, m = 0; if (ct_sea.EVP_CipherUpdate(x, to ? to + i : NULL, &m, (const unsigned char *)t.p + i, n) != 1 || m != n) return false; i += n; }
  return true;
}
/* Seals or opens, and gives an empty text if that did not work. What was opened is only handed on after the proof was right. */
static ty_FT ct_seal_do(ct_text key, ct_text once, ct_text data, ct_text about, bool open) {
  ty_FT r = { 0 }; pthread_once(&ct_sea_once, ct_sea_open); if (!ct_sea_there) { r.e = ct_fail(CT_T("this system has no OpenSSL 3, which sealing needs")); return r; }
  unsigned char k[CT_SEAL_KEY], end[CT_SEAL_TAG]; int m = 0; ct_text in = data; if (open) in.len -= CT_SEAL_TAG;
  /* GCM is safe for up to 64 GB with one key and one set of random bytes. */
  if (once.len != CT_SEAL_ONCE || in.len < 0 || in.len > (int64_t)1 << 35 || !ct_seal_read(key, k)) { r.e = ct_fail(CT_T("this can't be sealed or opened")); return r; }
  int64_t n = open ? in.len : in.len + CT_SEAL_TAG; ct_text out = ct_new_text(n, n); unsigned char *to = (unsigned char *)out.o->d; void *x = ct_sea.EVP_CIPHER_CTX_new();
  bool good = x && ct_sea.EVP_CipherInit_ex(x, ct_sea.EVP_aes_256_gcm(), NULL, k, (const unsigned char *)once.p, !open) == 1 && ct_seal_feed(x, NULL, about) && ct_seal_feed(x, to, in);
  if (good && open) { memcpy(end, data.p + in.len, sizeof end); good = ct_sea.EVP_CIPHER_CTX_ctrl(x, CT_TAG_SET, sizeof end, end) == 1; }
  good = good && ct_sea.EVP_CipherFinal_ex(x, end, &m) == 1 && m == 0; if (good && !open) good = ct_sea.EVP_CIPHER_CTX_ctrl(x, CT_TAG_GET, CT_SEAL_TAG, to + in.len) == 1;
  if (x) ct_sea.EVP_CIPHER_CTX_free(x); ct_sea.OPENSSL_cleanse(k, sizeof k); ct_sea.ERR_clear_error();
  if (good) r.v = out; else { if (n) ct_sea.OPENSSL_cleanse(to, (size_t)n); drop_T(&out); r.e = ct_fail(open ? CT_T("this can't be opened: it was changed, or sealed with another key or for something else") : CT_T("OpenSSL could not seal this")); }
  return r;
}
#ifdef CT_USE_rt_seal
static ty_FT rt_seal(ct_text key, ct_text once, ct_text data, ct_text about) { return ct_seal_do(key, once, data, about, false); }
#endif
#ifdef CT_USE_rt_unseal
static ty_FT rt_unseal(ct_text key, ct_text once, ct_text data, ct_text about) { return ct_seal_do(key, once, data, about, true); }
#endif
#endif
#endif
#endif
/* Methods that are outdated, for `std.outdated`. They come from OpenSSL as well, but nothing else depends on whether it still has them. */
#if defined(CT_USE_rt_old_sha1) || defined(CT_USE_rt_old_aes)
#if defined(__wasm__) || defined(__ANDROID__)
#ifdef __wasm__
#define CT_NO_OLD CT_T("outdated methods are not available on the web target")
#else
#define CT_NO_OLD CT_T("outdated methods are not available on Android yet")
#endif
#ifdef CT_USE_rt_old_sha1
static ty_FT rt_old_sha1(ct_text data) { ty_FT r = { 0 }; (void)data; r.e = ct_fail(CT_NO_OLD); return r; }
#endif
#ifdef CT_USE_rt_old_aes
static ty_FT rt_old_aes(ct_text key, ct_text start, ct_text data, bool open) { ty_FT r = { 0 }; (void)key; (void)start; (void)data; (void)open; r.e = ct_fail(CT_NO_OLD); return r; }
#endif
#else
#include <dlfcn.h>
#include <pthread.h>
#define CT_OLD_LIST(X) \
  X(void *, EVP_CIPHER_CTX_new, (void)) X(void, EVP_CIPHER_CTX_free, (void *)) X(const void *, EVP_aes_128_cbc, (void)) X(int, EVP_CipherInit_ex, (void *, const void *, void *, const unsigned char *, const unsigned char *, int)) \
  X(int, EVP_CipherUpdate, (void *, unsigned char *, int *, const unsigned char *, int)) X(int, EVP_CipherFinal_ex, (void *, unsigned char *, int *)) X(const void *, EVP_sha1, (void)) \
  X(int, EVP_Digest, (const void *, size_t, unsigned char *, unsigned int *, const void *, void *)) X(void, OPENSSL_cleanse, (void *, size_t)) X(void, ERR_clear_error, (void))
enum { CT_OLD_BLOCK = 16, CT_OLD_SHA1 = 20 };
#define CT_ONE(ret, name, args) ret (*name) args;
static struct { CT_OLD_LIST(CT_ONE) } ct_old;
#undef CT_ONE
static pthread_once_t ct_old_once = PTHREAD_ONCE_INIT; static bool ct_old_there;
static void ct_old_open(void) {
  void *c = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL); if (!c) return;
#define CT_ONE(ret, name, args) if (!(*(void **)&ct_old.name = dlsym(c, #name))) return;
  CT_OLD_LIST(CT_ONE)
#undef CT_ONE
  ct_old_there = true;
}
#define CT_OLD_MISSING CT_T("this system has no OpenSSL 3, which outdated methods need")
#ifdef CT_USE_rt_old_sha1
static ty_FT rt_old_sha1(ct_text data) {
  ty_FT r = { 0 }; pthread_once(&ct_old_once, ct_old_open); if (!ct_old_there) { r.e = ct_fail(CT_OLD_MISSING); return r; }
  unsigned char d[64]; unsigned int n = 0; bool good = ct_old.EVP_Digest(data.len ? data.p : "", (size_t)data.len, d, &n, ct_old.EVP_sha1(), NULL) == 1 && n == CT_OLD_SHA1; ct_old.ERR_clear_error();
  if (good) r.v = ct_copy_text((char *)d, CT_OLD_SHA1); else r.e = ct_fail(CT_T("OpenSSL does not offer SHA-1 here")); ct_old.OPENSSL_cleanse(d, sizeof d); return r;
}
#endif
#ifdef CT_USE_rt_old_aes
static ct_text *ct_old_size(const char *what, int64_t n) { char b[24]; ct_text p[3] = { { what, (int64_t)strlen(what), 0 }, CT_T(" of AES-128-CBC has 16 bytes, and this one has "), { b, ct_itoa(n, b), 0 } }; return ct_fail(ct_cat(3, p)); }
static ty_FT rt_old_aes(ct_text key, ct_text start, ct_text data, bool open) {
  ty_FT r = { 0 }; pthread_once(&ct_old_once, ct_old_open); if (!ct_old_there) { r.e = ct_fail(CT_OLD_MISSING); return r; }
  if (key.len != CT_OLD_BLOCK) { r.e = ct_old_size("the key", key.len); return r; } if (start.len != CT_OLD_BLOCK) { r.e = ct_old_size("the start", start.len); return r; }
  if (data.len > 1 << 30) { r.e = ct_fail(CT_T("AES-128-CBC takes 1 GB at most")); return r; }
  /* The same answer for everything that can't be opened. */
  if (open && (!data.len || data.len % CT_OLD_BLOCK)) { r.e = ct_fail(CT_T("this can't be opened")); return r; }
  int64_t room = data.len + CT_OLD_BLOCK; unsigned char *to = ct_alloc(room); int n = 0, m = 0; void *x = ct_old.EVP_CIPHER_CTX_new();
  bool good = x && ct_old.EVP_CipherInit_ex(x, ct_old.EVP_aes_128_cbc(), NULL, (const unsigned char *)key.p, (const unsigned char *)start.p, !open) == 1;
  good = good && (!data.len || ct_old.EVP_CipherUpdate(x, to, &n, (const unsigned char *)data.p, (int)data.len) == 1) && ct_old.EVP_CipherFinal_ex(x, to + n, &m) == 1;
  if (x) ct_old.EVP_CIPHER_CTX_free(x); ct_old.ERR_clear_error();
  if (good) r.v = ct_copy_text((char *)to, (int64_t)n + m); else r.e = ct_fail(open ? CT_T("this can't be opened") : CT_T("OpenSSL does not offer AES-128-CBC here"));
  ct_old.OPENSSL_cleanse(to, (size_t)room); ct_free(to); return r;
}
#endif
#endif
#endif
