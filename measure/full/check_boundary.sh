#!/bin/bash
set -euo pipefail
dir=".bench/4b/$1/boundary"
"$dir/native"
echo 'i686 synchronized return, unwind and four overlap alignments passed'
node - "$dir/wasm" <<'JS'
const fs = require('node:fs');
const moduleBytes = fs.readFileSync(process.argv[2]);
const {exports:e} = new WebAssembly.Instance(new WebAssembly.Module(moduleBytes), {
    env: {fault: (src,dst,reason) => {throw Error([src,dst,reason])}}
});
const total = e.boundary();
if (total !== 6) throw Error('boundary count '+total);
console.log('Wasm synchronized return, unwind and four overlap alignments passed', total);
JS
