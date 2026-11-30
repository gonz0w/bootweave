/* SPDX-License-Identifier: BSD-3-Clause */
/* Model unavailable native primitives without touching host state. */
#include "private_entry.h"

int bw_en_identity(uid_t *owner) { (void)owner; return 0; }
int bw_en_unveil(const char *path, const char *permissions)
{
    (void)path;
    (void)permissions;
    return -1;
}
int bw_en_pledge(void) { return -1; }
