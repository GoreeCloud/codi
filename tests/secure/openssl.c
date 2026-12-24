/* `runtime/codi_secure.h` names what it uses of OpenSSL itself. Where the header files are there, this makes sure that both agree.
   `ours.h` holds the lines from the runtime. */
#include <openssl/bio.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/x509.h>
#include "ours.h"
_Static_assert(CT_MEM_INFO == BIO_CTRL_INFO, "BIO_CTRL_INFO");
/* A pointer to anything stands for all pointers here, so only the number of arguments and the plain types are compared. */
#define CT_ONE(ret, name, args) static __typeof__(&name) name##_there; static void name##_same(void) { ret (*ours) args = (ret (*) args)name; (void)ours; (void)name##_there; }
CT_SIGN_LIST(CT_ONE)
int main(void) { return 0; }
