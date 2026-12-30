/* SPDX-License-Identifier: BSD-3-Clause */
/* Exercise the stock parent and its real child sockets without executing
 * installer programs, changing root, mounting media or opening devices. */
#include <unistd.h>

static int fixture_exec(const char *, char *const [], char *const []);
static ssize_t fixture_write(int, const void *, size_t);
#define write fixture_write
#define execve fixture_exec
#define chroot(path) strcmp((path), ".")
#define main supervisor_main
#include "../src/stock_supervisor.c"
#undef main
#undef chroot
#undef execve
#undef write

static const char *scenario;
static int checks;

static int
fault(const char *name)
{
    return !strcmp(scenario, name);
}

/* The parent and children share one pipe. Each observation precedes the
 * protocol action that allows the next participant to advance. */
static int
observe(const char *name)
{
    if (dprintf(STDERR_FILENO, "%s\n", name) < 0)
        _exit(81);
    return fault(name) ? -1 : 0;
}

/* Force the console error paths before any target operation is allowed. */
static ssize_t
fixture_write(int fd, const void *buf, size_t count)
{
    if (fd == STDOUT_FILENO && (fault("prompt-error") || fault("prompt-short"))) {
        (void)observe(scenario);
        if (fault("prompt-error")) {
            errno = EIO;
            return -1;
        }
        count /= 2;
    }
    return write(fd, buf, count);
}

#ifdef BW_LAUNCH_RELAY
#include "stock_relay.c"
#endif

/* Both ramdisk programs expect the private channel on descriptor 7. */
static void
exchange(char request_byte, const char *reply)
{
    char buf[2];
    size_t n = strlen(reply);

    if (n > sizeof(buf) || send(7, &request_byte, 1, MSG_NOSIGNAL) != 1 ||
        recv(7, buf, n, MSG_WAITALL) != (ssize_t)n ||
        memcmp(buf, reply, n))
        _exit(78);
}

static int
fixture_exec(const char *path, char *const args[], char *const env[])
{
    alarm(4);
    if (strcmp(path, args[0]) || args[1] || !env[0])
        _exit(81);
    if (!strcmp(path, "/bootweave/install")) {
        exchange(fault("order") ? 'B' : 'M', "M\n");
        exchange('B', "B\n");
        exchange('S', "S\n");
        _exit(observe("installed") ? 78 : 0);
    }
    if (strcmp(path, "/install.site") || fcntl(3, F_GETFD) != 0)
        _exit(81);
#ifdef BW_LAUNCH_RELAY
    relay_client();
#endif
    exchange(fault("early") ? 'C' : 'G', "T");
    if (observe("granted"))
        _exit(0); /* A clean child exit cannot replace completion. */
    exchange(fault("wrong") ? 'G' : 'C', "C");
    _exit(observe("acknowledged") ? 78 : 0);
}

int
bw_stock_target_open(struct bw_stock_target *t)
{
    t->owner = getpid();
    return observe("open");
}

int
bw_stock_sets(struct bw_stock_target *t)
{
    t->root_fd = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    return t->root_fd < 3 || observe("sets");
}

int
bw_stock_site(struct bw_stock_target *t)
{
    return t->root_fd < 3 || observe("site");
}

int
bw_stock_target_current(const struct bw_stock_target *t)
{
#ifdef BW_LAUNCH_RELAY
    if (fault("drift") && checks)
        return -1;
#endif
    return t->owner != getpid() || observe(++checks == 1 ? "before" : "after");
}

int
bw_stock_target_grant(struct bw_stock_target *t, int channel)
{
    /* Token only. No descriptor or authority is transferred. */
    return t->grant_attempted++ || observe("grant") ||
        send(channel, "T", 1, MSG_NOSIGNAL) != 1;
}

int bw_stock_media_open(void) { return observe("media"); }
int bw_stock_media_close(void) { return observe("release-media"); }

int
bw_stock_target_close(struct bw_stock_target *t)
{
    return (t->root_fd >= 0 && close(t->root_fd)) || observe("release-target");
}

int
main(int argc, char **argv)
{
    int status, result;

    if (argc != 2 || !getuid() || !geteuid())
        return 81;
    scenario = argv[1];
    alarm(8);
    result = supervisor_main(1, argv);
    if (waitpid(-1, &status, WNOHANG) != -1 || errno != ECHILD)
        return 81;
    return result;
}
