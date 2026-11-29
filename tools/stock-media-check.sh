#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause

PATH=/bin:/sbin:/usr/bin:/usr/sbin
LC_ALL=C
export PATH LC_ALL
unset CDPATH
set -f
exec 7<&-

refuse() {
    echo "Bootweave media refused: $1" >&2
    exit 78
}

digest() {
    [ "${#1}" -eq 64 ] || return 1
    case "$1" in
        *[!0-9a-f]*) return 1 ;;
    esac
}

regular() {
    [ -f "$1" ] && [ ! -L "$1" ]
}

pinned_file() {
    regular "$1" && actual=$(sha256 -q <"$1") && [ "$actual" = "$2" ]
}

[ "$#" -eq 4 ] || refuse 'expected media root, public key path, public key digest and manifest digest'
media=$1
key=$2
key_digest=$3
manifest_digest=$4
case "$media" in /*) ;; *) refuse 'media root must be absolute' ;; esac
case "$key" in /*) ;; *) refuse 'public key path must be absolute' ;; esac
if ! digest "$key_digest" || ! digest "$manifest_digest"; then
    refuse 'invalid digest'
fi
[ "$(uname -srmp)" = 'OpenBSD 8.0 amd64 amd64' ] || refuse 'unsupported platform'

publisher_key=/etc/signify/openbsd-80-base.pub
pinned_file "$key" "$key_digest" || refuse 'companion key mismatch'
regular "$publisher_key" || refuse 'missing stock publisher key'
publisher_digest=$(sha256 -q <"$publisher_key") || refuse 'unreadable stock publisher key'
[ "$key_digest" != "$publisher_digest" ] || refuse 'stock and companion require separate keys'

cd -P "$media" || refuse 'unavailable media root'
for directory in 8.0 8.0/amd64 bootweave; do
    [ -d "$directory" ] && [ ! -L "$directory" ] || refuse 'invalid media layout'
done
root=$(pwd -P) || refuse 'unavailable media path'
companion_manifest=$root/bootweave/SHA256.sig
pinned_file "$companion_manifest" "$manifest_digest" || refuse 'companion manifest mismatch'
cd 8.0/amd64 || refuse 'missing stock set directory'

# Keep the OpenBSD inventory distinct from the Bootweave-signed site archive.
set -- bsd bsd.mp bsd.rd base80.tgz comp80.tgz man80.tgz
for file in SHA256.sig "$@" stock-supervisor site80.tgz; do
    regular "$file" || refuse 'missing or indirect media artifact'
done
signify -Cq -p "$publisher_key" -x SHA256.sig "$@" >/dev/null 2>&1 ||
    refuse 'stock publisher verification failed'
signify -Cq -p "$key" -x "$companion_manifest" stock-supervisor site80.tgz >/dev/null 2>&1 ||
    refuse 'companion verification failed'

echo 'Bootweave media verified.'
