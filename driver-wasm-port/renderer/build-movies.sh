#!/usr/bin/env bash
# Build just the Bink demuxer and decoders from an upstream FFmpeg archive.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk="$root/driver-sf-web/boxedwine/runtime/emsdk"
if ! command -v emcc >/dev/null; then
    export EM_CONFIG="$sdk/.emscripten"
    export PATH="$sdk/upstream/emscripten:$PATH"
fi
out="$root/driver-wasm-port/build/renderer"
mkdir -p "$out"
archive="${1:-.bench/live/ffmpeg-7.1.1.tar.xz}"
echo "733984395e0dbbe5c046abda2dc49a5544e7e0e1e2366bba849222ae9e3a03b1  $archive" | sha256sum --check
work=$(dirname "$archive")/ffmpeg-7.1.1
if [[ ! -f "$work/configure" ]]; then tar -xf "$archive" -C "$(dirname "$archive")"; fi
cd "$work"
if [[ ! -f ffbuild/config.mak ]]; then
    ./configure --cc=emcc --ar=emar --ranlib=emranlib --nm=emnm --enable-cross-compile \
        --arch=wasm32 --target-os=none --disable-asm --disable-doc --disable-debug \
        --disable-autodetect --disable-pthreads --disable-programs --disable-everything \
        --disable-avdevice --disable-avfilter --disable-swscale --disable-network \
        --enable-demuxer=bink --enable-decoder=bink,binkaudio_dct,binkaudio_rdft \
        --extra-cflags=-msimd128
fi
make -j2
em++ -O3 -msimd128 -I. "$root/driver-wasm-port/renderer/movies.cpp" \
    libavformat/libavformat.a libavcodec/libavcodec.a libswresample/libswresample.a libavutil/libavutil.a \
    -sALLOW_MEMORY_GROWTH=1 -sENVIRONMENT=worker,node -sMODULARIZE=1 -sEXPORT_ES6=1 \
    -sEXPORTED_FUNCTIONS=_malloc,_free -sEXPORTED_RUNTIME_METHODS=HEAPU8 \
    -sFILESYSTEM=0 --no-entry -o "$out/movies.mjs"
