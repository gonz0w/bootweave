/* SPDX-License-Identifier: BSD-3-Clause */
/* Small direct child for bounded pipe supervision tests. */
#include <string.h>
#include <unistd.h>

int
main(int argc, char **argv)
{
    char output[4097];

    if (argc != 2)
        return 2;
    if (strcmp(argv[1], "output") == 0) {
        memset(output, 'X', sizeof(output));
        return write(STDOUT_FILENO, output, sizeof(output)) == (ssize_t)sizeof(output) ? 0 : 1;
    }
    if (strcmp(argv[1], "close-input") == 0)
        return close(STDIN_FILENO) == 0 ? 0 : 1;
    if (strcmp(argv[1], "wait") == 0) {
        sleep(2);
        return 0;
    }
    return 2;
}
