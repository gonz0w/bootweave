/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef BOOTWEAVE_STOCK_MEDIA_H
#define BOOTWEAVE_STOCK_MEDIA_H
#include "stock_target.h"

int bw_stock_media_open(void);
int bw_stock_sets(struct bw_stock_target *);
int bw_stock_site(struct bw_stock_target *);
int bw_stock_media_close(void);
#endif
