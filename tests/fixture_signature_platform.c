/* SPDX-License-Identifier: BSD-3-Clause */
/* Model an unsupported verifier before any process or confinement effects. */
#include "signature_verify.h"

int bw_sv_supported(void) { return 0; }
int bw_sv_child_limits(void) { return -1; }
int bw_sv_child_boundary(void) { return -1; }
int bw_sv_parent_boundary(int final) { (void)final; return -1; }
int bw_sv_closefrom(int low) { (void)low; return -1; }
