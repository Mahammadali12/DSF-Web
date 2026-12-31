// Check real lifted fault exits with an independent byte-range oracle.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {bind} from '../runtime/core.mjs';
const layout=JSON.parse(readFileSync('build/layout.json'));
const {e,byte,protect}=bind(new WebAssembly.Module(readFileSync('build/x86/test-access.wasm')),layout,[]);
const base=0x230000,limit=layout.limit;
let checks=0;
function probe(start,rights,p){
    const allowed=(address,mode)=>address>=start&&address<limit&&
        !!(rights[Math.floor((address-start)/4096)]&mode);
    for(const mode of [1,2])for(const n of [1,2,4,8,16])for(const group of [0,1]){
        const expected=allowed(p,mode)&&allowed(p+n-1,mode);
        const f=e['at'+group+'_'+8*n+'_'+mode];
        e.eax.value=p;e.fault.value=0;e.bad.value=0;e.ip.value=0;
        let value;
        try{value=f(0)>>>0}catch(err){assert(err instanceof WebAssembly.RuntimeError)}
        assert.equal(value,expected?p:undefined,`address ${p.toString(16)} size ${n} mode ${mode} pages ${rights}`);
        assert.equal(e.fault.value,expected?0:mode);
        assert.equal(e.ip.value,expected?0:0x5a23);
        assert.equal(e.bad.value>>>0,expected?0:p);
        checks++;
    }
}
for(const left of [0,1,2,3,5])for(const right of [0,1,2,3,5]){
    // Exercise both ends of a protection change, including revocation.
    protect(base,8192,3);
    protect(base+4096,4096,right);
    protect(base,4096,left);
    for(let offset=-18;offset<=1;offset++)probe(base,[left,right],base+4096+offset);
    protect(base+4096,4096,0);
    probe(base,[left,0],base+4095);
    protect(base,8192,1);
    probe(base,[1,1],base+4095);
}
protect(limit-4096,4096,3);
// Even if the C adapter has written a permission-like byte to scratch,
// out-of-range addresses must fault without reaching that storage.
byte[layout.pageMap+0x50000]=3;
for(const p of [0,65535,limit-16,limit-4,limit-1,limit,0x50000000,0xfffffffe,0xffffffff])
    probe(limit-4096,[3],p);
console.log(checks,'adjacent page, protection change and guest address limit checks passed');
