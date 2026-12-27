/* SPDX-License-Identifier: BSD-3-Clause */
/* Included only by the explicit research build, after wait_install. */
#include <sys/stat.h>
#include <sha2.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>

#ifndef BW_RELAY_SECONDS
#define BW_RELAY_SECONDS 120
#endif

static int
commit_tag(int fd, int root)
{
    struct stat st;
    unsigned char tag[32];
    char digest[SHA256_DIGEST_STRING_LENGTH];

    arc4random_buf(tag, sizeof(tag));
    return fstat(root, &st) || !SHA256Data(tag, sizeof(tag), digest) ||
        dprintf(1, "BW_LAUNCH_ENDPOINT %s %llu %llu\n", digest,
            (unsigned long long)st.st_dev, (unsigned long long)st.st_ino) < 0 ||
        send(fd, tag, sizeof(tag), MSG_DONTWAIT | MSG_NOSIGNAL) != sizeof(tag);
}

/* Stock remains blocked at S and setup owns the only client endpoint.
 * Neither may exit during the exchange. */
static int
relay_ready(int fd, pid_t stock, pid_t setup, time_t end)
{
    struct pollfd p = {.fd = fd, .events = POLLIN};
    struct timespec now;
    int status;

    do {
        if (clock_gettime(CLOCK_MONOTONIC, &now) || now.tv_sec >= end)
            break;
        if (wait_install(stock, &status, WNOHANG) ||
            wait_install(setup, &status, WNOHANG))
            break;
        if (fd == -1)
            return 1;
        int n = poll(&p, 1, 100);
        if (n > 0)
            return p.revents == POLLIN;
        if (n < 0 && errno != EINTR)
            break;
    } while (1);
    return 0;
}

static int
challenge_bytes(int fd, unsigned char *buf, size_t left)
{
    struct iovec iov = {buf, left};
    union { struct cmsghdr align; char data[CMSG_SPACE(sizeof(int))]; } ctl;
    struct msghdr m = {.msg_iov = &iov, .msg_iovlen = 1,
        .msg_control = ctl.data, .msg_controllen = sizeof(ctl)};
    ssize_t n = recvmsg(fd, &m, MSG_DONTWAIT);

    if (n <= 0)
        return -1;
    struct cmsghdr *c = CMSG_FIRSTHDR(&m);
    if (c) {
        if (c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS)
            for (size_t i = 0; CMSG_LEN(i + sizeof(int)) <= c->cmsg_len; i += sizeof(int)) {
                int unexpected;
                memcpy(&unexpected, (char *)CMSG_DATA(c) + i, sizeof(int));
                (void)close(unexpected);
            }
        return -1;
    }
    return (m.msg_flags & (MSG_CTRUNC | MSG_TRUNC)) ? -1 : (int)n;
}

static int
relay(int fd, struct bw_stock_target *target, pid_t stock, pid_t setup)
{
    struct timespec now;
    struct pollfd quiet[] = {{fd, POLLIN, 0}, {0, POLLIN, 0}};
    unsigned char challenge[32], proof[96];
    char line[194], hex[65];
    static const char alphabet[] = "0123456789abcdef";

    if (clock_gettime(CLOCK_MONOTONIC, &now))
        return -1;
    time_t end = now.tv_sec + BW_RELAY_SECONDS;
    for (size_t i = 0; i < sizeof(challenge);) {
        if (!relay_ready(fd, stock, setup, end))
            return -1;
        int n = challenge_bytes(fd, challenge + i, sizeof(challenge) - i);
        if (n <= 0)
            return -1;
        i += (size_t)n;
    }
    for (size_t i = 0; i < sizeof(challenge); i++) {
        hex[2*i] = alphabet[challenge[i] >> 4];
        hex[2*i+1] = alphabet[challenge[i] & 15];
    }
    hex[64] = 0;
    if (poll(quiet, 2, 0) || bw_stock_target_current(target) ||
        dprintf(1, "BW_LAUNCH_CHALLENGE %s\n", hex) < 0 ||
        !relay_ready(0, stock, setup, end) ||
        read(0, line, sizeof(line)) != 193 || line[192] != '\n')
        return -1;
    line[192] = 0;
    if (strspn(line, alphabet) != 192)
        return -1;
    for (size_t i = 0; i < sizeof(proof); i++)
        proof[i] = (unsigned char)((strchr(alphabet, line[2*i]) - alphabet) * 16 +
            (strchr(alphabet, line[2*i+1]) - alphabet));
    return poll(quiet, 2, 0) || bw_stock_target_current(target) ||
        !relay_ready(-1, stock, setup, end) ||
        send(fd, proof, sizeof(proof), MSG_DONTWAIT | MSG_NOSIGNAL) != sizeof(proof);
}
