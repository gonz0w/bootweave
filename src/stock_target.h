/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef BOOTWEAVE_STOCK_TARGET_H
#define BOOTWEAVE_STOCK_TARGET_H

#include <sys/types.h>

/* Private to the verified BIOS/amd64 stock installer supervisor. */
struct bw_stock_target {
    pid_t owner;
    int disk_fd;
    int root_fd;
    dev_t disk_device;
    ino_t disk_inode;
    dev_t raw_device;
    int grant_attempted;
    int close_attempted;
};

#define BW_STOCK_TARGET_INIT {.disk_fd = -1, .root_fd = -1}

/* Call after exact target confirmation and before launching the stock child. */
int bw_stock_target_open(struct bw_stock_target *);
int bw_stock_target_hold(struct bw_stock_target *);
/* Call from the same owner during the stock post-install hook. The socket
 * belongs to the already authenticated original setup session. A descriptor
 * received elsewhere does not prove that session or establish authority. */
int bw_stock_target_grant(struct bw_stock_target *, int);
int bw_stock_target_current(const struct bw_stock_target *);
int bw_stock_target_close(struct bw_stock_target *);

#endif
