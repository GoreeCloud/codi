/* Lets the Kotlin test read the library's count of memory blocks, which an ordinary build does not have. */
#include <stdint.h>
int64_t notes_blocks(void);
int64_t Java_Probe_blocks(void *env, void *me) { (void)env; (void)me; return notes_blocks(); }
