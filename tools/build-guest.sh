#!/bin/sh
# Run from a shell with the QNX SDP 8.0 environment sourced.
set -eu
project=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
guest_dir=${1:?"usage: tools/build-guest.sh NEW_GUEST_DIRECTORY"}
if [ -e "$guest_dir" ]; then
  echo "Guest directory must not already exist" >&2
  exit 2
fi
command -v qcc >/dev/null
command -v mkqnximage >/dev/null
make -C "$project" qnx QNX_VARIANT=gcc_ntox86_64
mkdir -p "$guest_dir/local/snippets"
case "$project" in *' '*|*'='*) echo "Use a project path without spaces or = for this QNX buildfile" >&2; exit 2;; esac
printf '[perms=0755 uid=0 gid=0] pulsewatch=%s/build/gcc_ntox86_64/pulsewatch\n[perms=0755 uid=0 gid=0] loadgen=%s/build/gcc_ntox86_64/loadgen\n[perms=0755 uid=0 gid=0] capture-qnx.sh=%s/tools/capture-qnx.sh\n' "$project" "$project" "$project" > "$guest_dir/local/snippets/data_files.pulsewatch"
cd "$guest_dir"
mkqnximage --type=qemu --arch=x86_64 --build
test -s output/disk-qemu
printf 'Guest disk created: %s/output/disk-qemu\n' "$PWD"
