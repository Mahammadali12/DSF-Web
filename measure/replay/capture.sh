#!/bin/bash
set -euxo pipefail
bash measure/build.sh
src="${DSF_BUILD_DIR:-.bench/src}/native-port"
sed -i 's/CENTERED,1280,720,flags/CENTERED,960,540,flags/
    /^int main()/i#include "scale.hpp"\nextern void record(Header,const unsigned char*);
    /if(!receive(payload.data(),hd.bytes))break;/a\        scale_command(hd,payload.data());record(hd,payload.data());
' "$src/renderer.cpp"
g++ -Wall -std=c++17 -O2 -I"$src" -Imeasure/replay "$src"/{renderer,timing}.cpp measure/replay/record.cpp -o "$src"/renderer -lSDL2 -lGL
