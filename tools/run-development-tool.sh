#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
set -eu

selector=${1:?development tool selector required}
shift
host=$(/usr/bin/uname -s)

if [ "$host" = OpenBSD ]; then
    bin_dir=/usr/local/bin
    python=$bin_dir/python3.14
else
    bin_dir=.tools/bin
    python=.tools/venv/bin/python3
fi

case "$selector" in
    openbsd)
        if [ "$host" != OpenBSD ]; then
            echo 'Builds and behavior tests require OpenBSD' >&2
            exit 77
        fi
        ;;
    bootstrap)
        if [ "$host" = OpenBSD ]; then
            exec "$python" -B tools/bootstrap-openbsd-tools.py
        fi
        exec python3 tools/bootstrap-tools.py
        ;;
    python)
        exec "$python" -B "$@"
        ;;
    shellcheck|gitleaks)
        exec "$bin_dir/$selector" "$@"
        ;;
    *)
        echo 'Unknown development tool selector' >&2
        exit 64
        ;;
esac
