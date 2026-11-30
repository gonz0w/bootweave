/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef BW_TEST_FIXTURE_SHA256_H
#define BW_TEST_FIXTURE_SHA256_H

#include <stddef.h>
#ifdef __OpenBSD__
#include <sys/types.h>
#include <sha2.h>
static unsigned char *
fixture_sha256(const void *input, size_t length, unsigned char out[32])
{
    SHA2_CTX ctx;
    SHA256Init(&ctx);
    SHA256Update(&ctx, input, length);
    SHA256Final(out, &ctx);
    return out;
}
#elif defined(__APPLE__)
#include <CommonCrypto/CommonDigest.h>
static unsigned char *
fixture_sha256(const void *input, size_t length, unsigned char out[32])
{
    return CC_SHA256(input, (CC_LONG)length, out);
}
#else
#error Unsupported fixture digest implementation
#endif

#endif
