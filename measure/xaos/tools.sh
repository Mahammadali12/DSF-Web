#!/bin/bash
set -euo pipefail
src=$PWD/measure/xaos
mkdir -p .bench/xaos
cd .bench/xaos
while read -r sha path; do
    deb=${path##*/}
    if ! test -f "$deb"; then curl --retry 2 -fsSLo "$deb" "https://deb.debian.org/debian/$path"; fi
    echo "$sha  $deb" | sha256sum -c -
    dpkg-deb -x "$deb" tool
done < "$src/debian.sha256"
