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

#ifdef BW_LAUNCH_RELAY
#include "stock_relay.h"
#endif

/* Stock stays blocked on S until the supervised setup has finished. */
static int
request(int fd, pid_t stock, pid_t setup, char expected)
{
    struct pollfd event = {.fd = fd, .events = POLLIN};
    char byte;
    int status, ready;

    do {
        if (wait_install(stock, &status, WNOHANG) != 0 ||
            (setup > 0 && wait_install(setup, &status, WNOHANG) != 0))
            return -1;
        ready = poll(&event, 1, 200);
    } while (ready == 0 || (ready < 0 && errno == EINTR));
    return ready > 0 && (event.revents & POLLIN) &&
        read(fd, &byte, 1) == 1 && byte == expected ? 0 : -1;
}

static void
setup_child(int root, int channel)
{
    char *const args[] = {"/install.site", NULL};
    char *const env[] = {"PATH=/bin:/sbin:/usr/bin:/usr/sbin", "LC_ALL=C", NULL};
    if (fchdir(root) || chroot(".") || chdir("/") ||
        (channel = fcntl(channel, F_DUPFD, 8)) < 0 || dup2(root, 3) < 0 ||
        dup2(channel, SETUP_CHANNEL) < 0 || fcntl(3, F_SETFD, 0))
        _exit(78);
    for (int fd = 4; fd < SETUP_CHANNEL; fd++)
        (void)close(fd);
    closefrom(SETUP_CHANNEL + 1);
    execve(args[0], args, env);
    _exit(78);
}

static int
commission(struct bw_stock_target *target, pid_t stock)
{
    int pair[2], status;
    if (bw_stock_target_current(target) ||
        socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair))
        return -1;
#ifdef BW_LAUNCH_RELAY
    if (commit_tag(pair[0], target->root_fd)) {
        (void)close(pair[0]);
        (void)close(pair[1]);
        return -1;
    }
#endif
    pid_t setup = fork();
    if (!setup)
        setup_child(target->root_fd, pair[1]);
    (void)close(pair[1]);
    int ok = setup > 0 &&
#ifdef BW_LAUNCH_RELAY
        !relay(pair[0], target, stock, setup) &&
#endif
        !request(pair[0], stock, setup, 'G') &&
        wait_install(stock, &status, WNOHANG) == 0 &&
        !bw_stock_target_grant(target, pair[0]) &&
        !request(pair[0], stock, setup, 'C') && !bw_stock_target_current(target) &&
        wait_install(stock, &status, WNOHANG) == 0 &&
        send(pair[0], "C", 1, MSG_DONTWAIT | MSG_NOSIGNAL) == 1;
    int closed = !close(pair[0]);
#ifdef BW_LAUNCH_RELAY
    if (!ok && setup > 0 && !wait_install(setup, &status, WNOHANG))
        (void)kill(setup, SIGKILL);
#endif
    if (setup <= 0 || wait_install(setup, &status, 0) != 1)
        return -1;
    return ok && closed && WIFEXITED(status) && !WEXITSTATUS(status) ? 0 : -1;
}

int
main(int argc, char **argv)
{
    struct bw_stock_target target = BW_STOCK_TARGET_INIT;
    int pair[2], status, media_result, completed = 0;
    static const char prompt[] =
        "Installing will overwrite disk wd0.\n"
        "Press Enter on a blank line to cancel.\n"
        "To continue, type install wd0\n";
    char confirmation[32];
    (void)argv;

    if (argc != 1 || !isatty(STDIN_FILENO) || !isatty(STDOUT_FILENO) ||
        setvbuf(stdin, NULL, _IONBF, 0))
        return 78;
    if (write(STDOUT_FILENO, prompt, sizeof(prompt) - 1) != (ssize_t)(sizeof(prompt) - 1))
        return 78;
    if (!fgets(confirmation, sizeof(confirmation), stdin) ||
        strcmp(confirmation, "install wd0\n"))
        return 78;
    if (bw_stock_target_open(&target) ||
        socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair))
        goto finish;
    pid_t child = fork();
    if (!child)
        install_child(pair[1]);
    (void)close(pair[1]);
    const char *phase = "MBS";
    for (; child > 0 && *phase; phase++) {
        if (request(pair[0], child, -1, *phase))
            break;
        int failed = *phase == 'M' ? bw_stock_media_open() :
            *phase == 'B' ? bw_stock_sets(&target) :
            (bw_stock_site(&target) || commission(&target, child));
        char reply[] = {*phase, '\n'};
        if (failed || wait_install(child, &status, WNOHANG) != 0 ||
            send(pair[0], reply, sizeof(reply), MSG_DONTWAIT | MSG_NOSIGNAL) != sizeof(reply))
            break;
    }
    int closed = !close(pair[0]);
    completed = child > 0 && wait_install(child, &status, 0) == 1 &&
        !*phase && closed && WIFEXITED(status) && !WEXITSTATUS(status);
    if (!completed)
        fputs("Bootweave installation or commissioning incomplete.\n", stderr);
finish:
    media_result = bw_stock_media_close();
    return bw_stock_target_close(&target) || media_result || !completed ? 78 : 0;
}
#else
int main(void) { return 78; }
#endif
