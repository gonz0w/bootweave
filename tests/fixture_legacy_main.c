/* SPDX-License-Identifier: BSD-3-Clause */
/* Exercise the preexisting unsupported branch with native headers intact. */
#include "plan.h"
#include "private_cli.h"
#include <string.h>
#include <unistd.h>

#undef __OpenBSD__
#include "../src/main.c"
