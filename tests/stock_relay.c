/* SPDX-License-Identifier: BSD-3-Clause */
/* Cooperating setup stand-in for the relay-only protocol matrix. */
static void
relay_client(void)
{
    unsigned char tag[32], reply[96];
    char commitment[SHA256_DIGEST_STRING_LENGTH];
    if (recv(7, tag, sizeof(tag), MSG_WAITALL) != sizeof(tag) ||
        !SHA256Data(tag, sizeof(tag), commitment))
        _exit(78);
    dprintf(2, "tag %s\n", commitment);
    if (fault("lost"))
        _exit(78);
    if (fault("stall"))
        pause();
    unsigned char challenge[33] = {1};
    struct iovec iov = {challenge, fault("extra") ? 33 : 32};
    struct msghdr m = {.msg_iov = &iov, .msg_iovlen = 1};
    union { struct cmsghdr c; char bytes[CMSG_SPACE(sizeof(int))]; } control = {0};
    if (fault("rights")) {
        m.msg_control = control.bytes;
        m.msg_controllen = sizeof(control.bytes);
        struct cmsghdr *c = CMSG_FIRSTHDR(&m);
        c->cmsg_level = SOL_SOCKET;
        c->cmsg_type = SCM_RIGHTS;
        c->cmsg_len = CMSG_LEN(sizeof(int));
        int fd = 3;
        memcpy(CMSG_DATA(c), &fd, sizeof(fd));
    }
    if (sendmsg(7, &m, MSG_NOSIGNAL) != (ssize_t)iov.iov_len ||
        recv(7, reply, sizeof(reply), MSG_WAITALL) != sizeof(reply))
        _exit(78);
    for (size_t i = 0; i < sizeof(reply); i++)
        if (reply[i] != 0xab)
            _exit(78);
    observe("relayed");
}
