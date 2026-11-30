/* SPDX-License-Identifier: BSD-3-Clause */
/* Compile the existing foreign-host refusal entry without native effects. */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#undef __OpenBSD__

#if defined(BW_REFUSAL_INSTALLED)
#define AUTH_INSTALLED
#include "../../installed/check.c"
#elif defined(BW_REFUSAL_PLACEMENT)
#include "../placement_check.c"
#elif defined(BW_REFUSAL_REVIEW)
#include "../review_check.c"
#else
#error Missing refusal fixture selection
#endif
