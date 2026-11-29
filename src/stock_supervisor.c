/* SPDX-License-Identifier: BSD-3-Clause */
#include "stock_media.h"

#if defined(__OpenBSD__) && defined(__amd64__)
#include <sys/socket.h>
#include <sys/wait.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define SETUP_CHANNEL 7

static void
install_child(int channel)
{
    char *const args[] = {"/bootweave/install", NULL};
    char *const environment[] = {
        "PATH=/sbin:/bin:/usr/bin:/usr/sbin:/", "LC_ALL=C", "TERM=vt220",
        "VNAME=8.0", "VERSION=80", "ARCH=amd64", "OBSD=OpenBSD/amd64 8.0", NULL
    };

    if (dup2(channel, SETUP_CHANNEL) != SETUP_CHANNEL ||
        fcntl(SETUP_CHANNEL, F_SETFD, 0))
        _exit(78);
    for (int i = 3; i < SETUP_CHANNEL; i++)
        (void)close(i);
    closefrom(SETUP_CHANNEL + 1);
    execve(args[0], args, environment);
    _exit(78);
}

static int
wait_install(pid_t child, int *status, int flags)
{
    pid_t result;
    do {
        result = waitpid(child, status, flags);
    } while (result < 0 && errno == EINTR);
    return result == child ? 1 : result == 0 ? 0 : -1;
}

int
main(int argc, char **argv)
{
    struct bw_stock_target target = BW_STOCK_TARGET_INIT;
    int pair[2], status = 0, granted = 0, completed = 0, waited = 0;
    int media_result, channel_closed = 0;
    const char *phases = "MBS";
    char confirmation[32], request;
    pid_t child = -1;
    (void)argv;

    if (argc != 1 || !isatty(STDIN_FILENO) || !isatty(STDOUT_FILENO) ||
        setvbuf(stdin, NULL, _IONBF, 0))
        return 78;
    puts("Type install wd0 to confirm the only writable installer disk.");
    if (!fgets(confirmation, sizeof(confirmation), stdin) ||
        strcmp(confirmation, "install wd0\n"))
        return 78;
    if (bw_stock_target_open(&target))
        goto finish;
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair))
        goto finish;
    child = fork();
    if (child == 0)
        install_child(pair[1]);
    (void)close(pair[1]);
    if (child < 0) {
        (void)close(pair[0]);
        goto finish;
    }

    /* Keep the original child and target. A descendant holding the channel
     * cannot issue a late request after the stock installer has retired. */
    struct pollfd event = {.fd = pair[0], .events = POLLIN};
    while ((waited = wait_install(child, &status, WNOHANG)) == 0) {
        int ready = poll(&event, 1, 200);
        if (!ready || (ready < 0 && errno == EINTR))
            continue;
        if (ready < 0 || !(event.revents & POLLIN) ||
            read(pair[0], &request, sizeof(request)) != sizeof(request))
            break;
        waited = wait_install(child, &status, WNOHANG);
        if (waited != 0)
            break;
        if (*phases) {
            if (request != *phases)
                break;
            int failed = request == 'M' ? bw_stock_media_open() :
                request == 'B' ? bw_stock_sets(&target) : bw_stock_site(&target);
            char reply[] = {request, '\n'};
            waited = wait_install(child, &status, WNOHANG);
            if (waited != 0 || failed || send(pair[0], reply, sizeof(reply),
                MSG_DONTWAIT | MSG_NOSIGNAL) != sizeof(reply))
                break;
            phases++;
            continue;
        }
        if (!granted && request == 'G') {
            if (bw_stock_target_grant(&target, pair[0]))
                break;
            granted = 1;
            continue;
        }
        if (!granted || request != 'C' || bw_stock_target_current(&target))
            break;
        /* Setup waits for the reply before exiting so the original stock
         * child stays live while we verify and acknowledge completion. */
        waited = wait_install(child, &status, WNOHANG);
        if (waited == 0)
            completed = send(pair[0], &request, sizeof(request),
                MSG_DONTWAIT | MSG_NOSIGNAL) == sizeof(request);
        break;
    }
    channel_closed = !close(pair[0]);
    if (waited == 0)
        waited = wait_install(child, &status, 0);
    if (!target.grant_attempted)
        fputs("Bootweave did not receive a grant request from installer setup.\n", stderr);
    else if (!granted)
        fputs("Bootweave refused the installer target grant.\n", stderr);
    else if (!completed)
        fputs("Bootweave did not verify installer setup completion.\n", stderr);
finish:
    media_result = bw_stock_media_close();
    if (bw_stock_target_close(&target) || media_result)
        return 78;
    return completed && channel_closed && waited == 1 &&
        WIFEXITED(status) && WEXITSTATUS(status) == 0
        ? 0 : 78;
}
#else
int main(void) { return 78; }
#endif
