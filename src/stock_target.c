/* SPDX-License-Identifier: BSD-3-Clause */
#include "stock_target.h"

#if defined(__OpenBSD__) && defined(__amd64__)
#include <sys/disklabel.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

#define RAW_TARGET "/dev/rwd0c"
#define ROOT_DEVICE "/dev/wd0a"
#define TARGET_ROOT "/mnt"

static int
installer(void)
{
    struct utsname u;
    char version[1024];
    size_t size = sizeof(version);
    int mib[] = {CTL_KERN, KERN_VERSION};

    return !getuid() && !geteuid() && !getgid() && !getegid() &&
        !uname(&u) && !strcmp(u.sysname, "OpenBSD") &&
        !strcmp(u.release, "8.0") && !strcmp(u.machine, "amd64") &&
        !sysctl(mib, 2, version, &size, NULL, 0) && size <= sizeof(version) &&
        memchr(version, '\0', size) && strstr(version, "(RAMDISK_CD)") != NULL;
}

static int
single_disk(void)
{
    int mib[] = {CTL_HW, HW_DISKNAMES};
    char names[256], *next = names, *record, *duid;
    size_t size = sizeof(names);
    int found = 0;

    if (sysctl(mib, 2, names, &size, NULL, 0) || size > sizeof(names) ||
        !memchr(names, '\0', size))
        return 0;
    while ((record = strsep(&next, ",")) != NULL) {
        duid = strchr(record, ':');
        if (duid == NULL)
            return 0;
        *duid = '\0';
        if (!strcmp(record, "wd0")) {
            if (found++)
                return 0;
        } else if (strcmp(record, "rd0") &&
            (strlen(record) != 3 || strncmp(record, "cd", 2) ||
            record[2] < '0' || record[2] > '9')) {
            return 0;
        }
    }
    return found == 1;
}

static int
same(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

static int
raw_node(const struct stat *node)
{
    return S_ISCHR(node->st_mode) && !node->st_uid && !(node->st_mode & 0022);
}

static int
disk_current(const struct bw_stock_target *t, struct stat *disk)
{
    struct stat named;

    /* Stock MAKEDEV can replace the name while the original vnode is held.
     * Keep the original descriptor and require the new name to identify the
     * same kernel device on the same installer filesystem. */
    return t->disk_fd >= 3 && !fstat(t->disk_fd, disk) &&
        raw_node(disk) && disk->st_dev == t->disk_device &&
        disk->st_ino == t->disk_inode && disk->st_rdev == t->raw_device &&
        !lstat(RAW_TARGET, &named) && raw_node(&named) &&
        named.st_dev == t->disk_device && named.st_rdev == t->raw_device;
}

static int
ramdisk_command(const char *directory, char *const args[])
{
    char *const environment[] = {"PATH=/bin:/sbin:/usr/bin:/usr/sbin", "LC_ALL=C", NULL};
    pid_t child = fork();

    if (child == 0) {
        closefrom(3);
        if (chdir(directory))
            _exit(78);
        execve(args[0], args, environment);
        _exit(78);
    }
    if (child < 0)
        return -1;
    int status;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    return waited == child && WIFEXITED(status) && !WEXITSTATUS(status) ? 0 : -1;
}

int
bw_stock_target_open(struct bw_stock_target *t)
{
    char *const nodes[] = {"/bin/sh", "MAKEDEV", "wd0", "cd1", NULL};
    struct stat disk, named;

    if (!t || t->owner || t->disk_fd != -1 || t->root_fd != -1 ||
        t->grant_attempted || t->close_attempted || !installer() || !single_disk())
        return -1;
    t->owner = getpid();
    if (ramdisk_command("/dev", nodes) || !single_disk())
        return -1;
    t->disk_fd = open(RAW_TARGET, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (t->disk_fd < 3 || fstat(t->disk_fd, &disk) ||
        lstat(RAW_TARGET, &named) || !same(&disk, &named))
        return -1;
    t->disk_device = disk.st_dev;
    t->disk_inode = disk.st_ino;
    t->raw_device = disk.st_rdev;
    return disk_current(t, &disk) ? 0 : -1;
}

static int
root_current(const struct bw_stock_target *t, int *async)
{
    struct stat disk, block, root, named;
    struct statfs fs;

    if (!(single_disk() && disk_current(t, &disk) &&
        !lstat(ROOT_DEVICE, &block) && S_ISBLK(block.st_mode) &&
        !block.st_uid && !(block.st_mode & 0022) &&
        DISKUNIT(disk.st_rdev) == DISKUNIT(block.st_rdev) &&
        t->root_fd >= 3 && !fstat(t->root_fd, &root) &&
        !lstat(TARGET_ROOT, &named) && same(&root, &named) &&
        S_ISDIR(root.st_mode) && !root.st_uid && !root.st_gid &&
        (root.st_mode & 07777) == 0755 && root.st_dev == block.st_rdev &&
        !fstatfs(t->root_fd, &fs) && !fs.f_owner &&
        (fs.f_flags & MNT_LOCAL) && !(fs.f_flags & MNT_RDONLY) &&
        !strcmp(fs.f_fstypename, "ffs") && !strcmp(fs.f_mntonname, TARGET_ROOT) &&
        !strcmp(fs.f_mntfromname, ROOT_DEVICE)))
        return 0;
    *async = (fs.f_flags & MNT_ASYNC) != 0;
    return 1;
}


int
bw_stock_target_hold(struct bw_stock_target *t)
{
    char *const mount[] = {"/sbin/mount", "-u", "-o", "noasync", TARGET_ROOT, NULL};
    int async;
    if (!t || t->owner != getpid() || t->root_fd != -1 || t->close_attempted)
        return -1;
    t->root_fd = open(TARGET_ROOT, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (!root_current(t, &async)) {
        warnx("installer grant target identity refused");
        return -1;
    }
    if ((async && ramdisk_command("/", mount)) || !root_current(t, &async) || async) {
        warnx("installer grant target mount readback refused");
        return -1;
    }
    return 0;
}

int
bw_stock_target_grant(struct bw_stock_target *t, int channel)
{
    struct sockaddr_storage peer;
    socklen_t size = sizeof(peer);
    char kind = 'T';
    struct iovec data = {.iov_base = &kind, .iov_len = sizeof(kind)};
    union {
        struct cmsghdr align;
        unsigned char bytes[CMSG_SPACE(sizeof(int))];
    } control = {0};
    struct msghdr message = {
        .msg_iov = &data, .msg_iovlen = 1,
        .msg_control = control.bytes, .msg_controllen = sizeof(control.bytes)
    };

    if (!t || t->owner != getpid() || t->grant_attempted || t->close_attempted)
        return -1;
    t->grant_attempted = 1;
    if (channel < 3 || channel == t->disk_fd ||
        getpeername(channel, (struct sockaddr *)&peer, &size) ||
        peer.ss_family != AF_UNIX || !installer()) {
        warnx("installer grant channel or environment refused");
        return -1;
    }
    if (bw_stock_target_current(t))
        return -1;
    struct cmsghdr *header = CMSG_FIRSTHDR(&message);
    header->cmsg_level = SOL_SOCKET;
    header->cmsg_type = SCM_RIGHTS;
    header->cmsg_len = CMSG_LEN(sizeof(t->root_fd));
    memcpy(CMSG_DATA(header), &t->root_fd, sizeof(t->root_fd));
    if (sendmsg(channel, &message, MSG_NOSIGNAL) != sizeof(kind)) {
        warnx("installer grant delivery failed");
        return -1;
    }
    return 0;
}

int
bw_stock_target_current(const struct bw_stock_target *t)
{
    int async;
    return t && t->owner == getpid() && t->root_fd >= 3 &&
        !t->close_attempted && root_current(t, &async) && !async ? 0 : -1;
}

int
bw_stock_target_close(struct bw_stock_target *t)
{
    if (!t || t->owner != getpid() || t->close_attempted)
        return -1;
    t->close_attempted = 1;
    int failure = 0;
    if (t->root_fd >= 0) {
        if (close(t->root_fd))
            failure = 1;
        else
            t->root_fd = -1;
    }
    if (t->disk_fd >= 0) {
        if (close(t->disk_fd))
            failure = 1;
        else
            t->disk_fd = -1;
    }
    return failure ? -1 : 0;
}
#else
int bw_stock_target_open(struct bw_stock_target *t) { (void)t; return -1; }
int bw_stock_target_grant(struct bw_stock_target *t, int channel)
{ (void)t; (void)channel; return -1; }
int bw_stock_target_current(const struct bw_stock_target *t) { (void)t; return -1; }
int bw_stock_target_close(struct bw_stock_target *t) { (void)t; return -1; }
#endif
