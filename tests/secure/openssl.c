/* `runtime/codi_secure.h` names what it uses of OpenSSL itself. Where the header files are there, this makes sure that both agree.
   `ours.h` holds the lines from the runtime. */
#include <openssl/bio.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/x509.h>
#include "ours.h"
_Static_assert(CT_MEM_INFO == BIO_CTRL_INFO, "BIO_CTRL_INFO");
_Static_assert(CT_TAG_GET == EVP_CTRL_AEAD_GET_TAG && CT_TAG_SET == EVP_CTRL_AEAD_SET_TAG, "EVP_CTRL_AEAD_*_TAG");
/* A pointer to anything stands for all pointers here, so only the number of arguments and the plain types are compared. */
#define CT_ONE(ret, name, args) static __typeof__(&name) name##_there; static void name##_same(void) { ret (*ours) args = (ret (*) args)name; (void)ours; (void)name##_there; }
CT_SIGN_LIST(CT_ONE)
#undef CT_ONE
#define CT_ONE(ret, name, args) static void name##_sealing(void) { ret (*ours) args = (ret (*) args)name; (void)ours; }
CT_SEAL_LIST(CT_ONE)
#undef CT_ONE
#define CT_ONE(ret, name, args) static void name##_outdated(void) { ret (*ours) args = (ret (*) args)name; (void)ours; }
CT_OLD_LIST(CT_ONE)
int main(void) { return 0; }
