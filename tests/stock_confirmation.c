/* SPDX-License-Identifier: BSD-3-Clause */
/* Link the real supervisor against inert operations. The exit status tells
 * the terminal test whether confirmation reached the first disk operation. */
#include "../src/stock_media.h"
#include <unistd.h>

int bw_stock_target_open(struct bw_stock_target *target)
{
    (void)target;
    _exit(79);
}

int bw_stock_target_current(const struct bw_stock_target *target)
{
    (void)target;
    _exit(80);
}

int bw_stock_target_grant(struct bw_stock_target *target, int fd)
{
    (void)target;
    (void)fd;
    _exit(80);
}

int bw_stock_sets(struct bw_stock_target *target)
{
    (void)target;
    _exit(80);
}

int bw_stock_site(struct bw_stock_target *target)
{
    (void)target;
    _exit(80);
}

int bw_stock_target_close(struct bw_stock_target *target)
{
    (void)target;
    _exit(80);
}

int bw_stock_media_open(void) { _exit(80); }
int bw_stock_media_close(void) { _exit(80); }
