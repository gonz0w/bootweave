/* SPDX-License-Identifier: BSD-3-Clause */
/* Unprivileged scratch-directory test. No disk, mount or supervisor entry. */
#include "../src/stock_media.c"

int
main(void)
{
    const char digest[] = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    int root, data, tar, result;
    char bytes[3];

    if (!getuid() || mkdir("original", 0700))
        return 1;
    root = open("original", O_DIRECTORY | O_RDONLY);
    data = open("input", O_RDONLY | O_NOFOLLOW);
    tar = open("fixture.tgz", O_RDONLY | O_NOFOLLOW);
    if (root < 0 || data < 0 || tar < 0 || !matches(data, digest))
        return 1;
    if (rename("original", "held") || mkdir("original", 0700) ||
        rename("input", "verified-input") || copy_file(root, "kernel", data) ||
        copy_file(root, "kernel", data) == 0 || extract(root, tar))
        return 1;
    result = open("held/member", O_RDONLY);
    if (result < 0 || read(result, bytes, sizeof(bytes)) != 3 ||
        memcmp(bytes, "abc", 3) || close(result))
        return 1;
    result = open("held/kernel", O_RDONLY);
    if (result < 0 || read(result, bytes, sizeof(bytes)) != 3 ||
        memcmp(bytes, "abc", 3) || close(result) || !access("original/member", F_OK) ||
        !access("original/kernel", F_OK) || !access("input", F_OK))
        return 1;
    return close(tar) || close(data) || close(root);
}
