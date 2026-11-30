/* SPDX-License-Identifier: BSD-3-Clause */
/* The fixture measures the composition's unavailable-hash refusal. */
#include "policy_binding.h"

int
bw_policy_sha256(const unsigned char *data, size_t length, unsigned char out[32])
{
    (void)data;
    (void)length;
    (void)out;
    return 0;
}
