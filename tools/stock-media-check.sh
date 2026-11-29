#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause

PATH=/bin:/sbin:/usr/bin:/usr/sbin
LC_ALL=C
export PATH LC_ALL
unset CDPATH
umask 077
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

stock_only() (
    cd "$1" || exit 1
    shift
    set +f
    for item in * .[!.]* ..?*; do
        [ -e "$item" ] || [ -L "$item" ] || continue
        for allowed do
            [ "$item" != "$allowed" ] || continue 2
        done
        exit 1
    done
)

pinned_file() {
    regular "$1" && actual=$(sha256 -q <"$1") && [ "$actual" = "$2" ]
}

case "$#" in
    4|5) ;;
    *) refuse 'expected media root, public key path, public key digest, manifest digest and optional staging parent' ;;
esac
media=$1
key=$2
key_digest=$3
manifest_digest=$4
staging_parent=${5-}
case "$media" in /*) ;; *) refuse 'media root must be absolute' ;; esac
case "$key" in /*) ;; *) refuse 'public key path must be absolute' ;; esac
if [ "$#" -eq 5 ]; then
    case "$staging_parent" in /*) ;; *) refuse 'staging parent must be absolute' ;; esac
    [ -d "$staging_parent" ] && [ ! -L "$staging_parent" ] || refuse 'invalid staging parent'
fi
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
sets=$root/8.0/amd64
companion=$sets

# The source archive uses the established lab layout. A staged handoff puts
# only OpenBSD sets in the directory presented to the stock installer.
set -- bsd bsd.mp bsd.rd base80.tgz comp80.tgz man80.tgz
if [ -e "$root/bootweave/stock-supervisor" ] || [ -L "$root/bootweave/stock-supervisor" ] ||
   [ -e "$root/bootweave/site80.tgz" ] || [ -L "$root/bootweave/site80.tgz" ]; then
    companion=$root/bootweave
    stock_only "$sets" SHA256.sig "$@" || refuse 'unexpected entry in stock set directory'
fi
for file in SHA256.sig "$@"; do
    regular "$sets/$file" || refuse 'missing or indirect stock artifact'
done
for file in stock-supervisor site80.tgz; do
    regular "$companion/$file" || refuse 'missing or indirect companion artifact'
done
stage=
if [ -n "$staging_parent" ]; then
    stage=$(mktemp -d "$staging_parent/bootweave-media.XXXXXXXX") || refuse 'cannot create staging directory'
    trap 'cd / && rm -r -- "$stage"' EXIT
    trap 'exit 78' HUP INT TERM
    mkdir -p "$stage/8.0/amd64" "$stage/bootweave" || refuse 'cannot create staged layout'
    for file in SHA256.sig "$@"; do
        cp "$sets/$file" "$stage/8.0/amd64/$file" || refuse 'cannot stage stock file'
    done
    for file in stock-supervisor site80.tgz; do
        cp "$companion/$file" "$stage/bootweave/$file" || refuse 'cannot stage companion file'
    done
    cp "$companion_manifest" "$stage/bootweave/SHA256.sig" || refuse 'cannot stage companion manifest'
    sets=$stage/8.0/amd64
    companion=$stage/bootweave
    companion_manifest=$companion/SHA256.sig
    pinned_file "$companion_manifest" "$manifest_digest" || refuse 'staged manifest mismatch'
fi

cd "$sets" || refuse 'missing stock set directory'
signify -Cq -p "$publisher_key" -x SHA256.sig "$@" >/dev/null 2>&1 ||
    refuse 'stock publisher verification failed'
cd "$companion" || refuse 'missing companion directory'
pinned_file "$key" "$key_digest" || refuse 'companion key mismatch'
signify -Cq -p "$key" -x "$companion_manifest" stock-supervisor site80.tgz >/dev/null 2>&1 ||
    refuse 'companion verification failed'

if [ -n "$stage" ]; then
    echo "$stage"
    trap - EXIT HUP INT TERM
else
    echo 'Bootweave media verified.'
fi
