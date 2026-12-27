#!/bin/bash
set -eu
export WINEPREFIX="$PWD/prefix" WINEDEBUG=-all WINEDLLOVERRIDES='mscoree,mshtml='
export WINESERVER="$PWD/local/usr/bin/wineserver64" WINELOADER="$PWD/local/usr/bin/wine64"
export PATH="$PWD/local/usr/bin:$PATH"
exec "$WINELOADER" "$@"
