/* SPDX-License-Identifier: BSD-3-Clause */
#include "stock_media.h"

#if defined(__OpenBSD__) && defined(__amd64__)
#include <sys/stat.h>
#include <sys/mount.h>
#include <sys/wait.h>
#include <errno.h>
#include <fcntl.h>
#include <sha2.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define MEDIA "/bwmedia"
#define STOCK MEDIA "/8.0/amd64/"
static const char *const files[] = {
    STOCK "bsd", STOCK "bsd.mp", STOCK "bsd.rd", STOCK "base80.tgz",
    STOCK "comp80.tgz", STOCK "man80.tgz", MEDIA "/bootweave/site80.tgz"
};
enum { BASE = 3, SITE = 6 };
static int held[sizeof(files) / sizeof(files[0])];
static size_t count;
static int made_directory, mounted;

static int
child_result(pid_t child)
{
    pid_t waited;
    int status;
    if (child < 0)
        return -1;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    return waited == child && WIFEXITED(status) && !WEXITSTATUS(status) ? 0 : -1;
}

static char *const environment[] = {"PATH=/bin:/sbin:/usr/bin:/usr/sbin", "LC_ALL=C", NULL};

static int
mount_media(void)
{
    if (mkdir(MEDIA, 0700))
        return -1;
    made_directory = 1;
    pid_t child = fork();
    if (child == 0) {
        closefrom(3);
        execle("/sbin/mount", "mount", "-t", "cd9660", "-o", "ro", "/dev/cd1c",
            MEDIA, (char *)NULL, environment);
        _exit(78);
    }
    if (child_result(child))
        return -1;
    mounted = 1;
    return 0;
}

static int
matches(int fd, const char *expected)
{
    SHA2_CTX hash;
    unsigned char buffer[32768];
    char digest[SHA256_DIGEST_STRING_LENGTH];
    ssize_t n;

    SHA256Init(&hash);
    while ((n = read(fd, buffer, sizeof(buffer))) > 0)
        SHA256Update(&hash, buffer, (size_t)n);
    return n == 0 && SHA256End(&hash, digest) && !strcmp(digest, expected) &&
        lseek(fd, 0, SEEK_SET) == 0;
}

int
bw_stock_media_open(void)
{
    FILE *pins = fopen("/bootweave/media.pins", "r");
    struct stat st;
    struct statfs fs;
    char line[SHA256_DIGEST_STRING_LENGTH + 1];
    int ok = 0;

    if (!pins)
        return -1;
    if (mount_media())
        goto done;
    while (count < sizeof(files) / sizeof(files[0])) {
        int fd = open(files[count], O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
        if (fd < 0)
            goto done;
        held[count++] = fd;
        if (fstat(fd, &st) || !S_ISREG(st.st_mode) || fstatfs(fd, &fs) ||
            !(fs.f_flags & MNT_RDONLY) || strcmp(fs.f_fstypename, "cd9660") ||
            strcmp(fs.f_mntonname, MEDIA) || strcmp(fs.f_mntfromname, "/dev/cd1c") ||
            !fgets(line, sizeof(line), pins) || strlen(line) != sizeof(line) - 1 ||
            line[sizeof(line) - 2] != '\n')
            goto done;
        line[sizeof(line) - 2] = 0;
        if (!matches(fd, line))
            goto done;
    }
    ok = fgetc(pins) == EOF && !ferror(pins);
done:
    return fclose(pins) == 0 && ok ? 0 : -1;
}

/* The ramdisk owns tar and its environment. Only stdin and the held working
 * directory cross exec. The private setup channel stays with its owner. */
static int
extract(int root, int archive)
{
    pid_t child = fork();
    if (child == 0) {
        if (fchdir(root) || dup2(archive, STDIN_FILENO) < 0)
            _exit(78);
        closefrom(3);
        execle("/bin/tar", "tar", "-xzpf", "-", (char *)NULL,
            environment);
        _exit(78);
    }
    return child_result(child);
}

static int
copy_file(int root, const char *name, int source)
{
    unsigned char buf[32768];
    int out = openat(root, name, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0644);
    ssize_t n, written;
    if (out < 0)
        return -1;
    while ((n = read(source, buf, sizeof(buf))) > 0) {
        for (ssize_t i = 0; i < n; i += written) {
            written = write(out, buf + i, (size_t)(n - i));
            if (written <= 0)
                goto done;
        }
    }
done:
    return close(out) == 0 && n == 0 ? 0 : -1;
}

int
bw_stock_sets(struct bw_stock_target *t)
{
    if (count != SITE + 1 || bw_stock_target_hold(t))
        return -1;
    for (size_t i = 0; i < SITE; i++) {
        if (bw_stock_target_current(t))
            return -1;
        if (i < BASE) {
            if (copy_file(t->root_fd, strrchr(files[i], '/') + 1, held[i]))
                return -1;
        } else if (extract(t->root_fd, held[i])) {
            return -1;
        }
        if (i == BASE) {
            int etc = openat(t->root_fd, "var/sysmerge/etc.tgz", O_RDONLY | O_NOFOLLOW);
            if (etc < 0)
                return -1;
            int result = extract(t->root_fd, etc);
            if (close(etc) || result)
                return -1;
        }
    }
    int sums = open("/bootweave/stock.SHA256", O_RDONLY | O_NOFOLLOW);
    if (sums < 0)
        return -1;
    int result = copy_file(t->root_fd, "var/db/installed.SHA256", sums);
    return close(sums) || result || bw_stock_target_current(t) ? -1 : 0;
}

int
bw_stock_site(struct bw_stock_target *t)
{
    struct stat hook;
    return bw_stock_target_current(t) || extract(t->root_fd, held[SITE]) ||
        bw_stock_target_current(t) ||
        fstatat(t->root_fd, "install.site", &hook, AT_SYMLINK_NOFOLLOW) ||
        !S_ISREG(hook.st_mode) || hook.st_uid || hook.st_gid ||
        (hook.st_mode & 0022) || !(hook.st_mode & 0100) ? -1 : 0;
}

int
bw_stock_media_close(void)
{
    int result = 0;
    while (count)
        if (close(held[--count]))
            result = -1;
    if (mounted && unmount(MEDIA, 0))
        return -1;
    if (made_directory && rmdir(MEDIA))
        return -1;
    return result;
}
#endif
