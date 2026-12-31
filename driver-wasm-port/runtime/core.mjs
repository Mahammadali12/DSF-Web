import {bindWhole} from './whole.mjs';
// One immutable PE identity per module. No evaluation of guest bytes as JS.
export const regs = ['eax','ecx','edx','ebx','esp','ebp','esi','edi','flags'];
export function bind(module, layout, targets) {
    const e = layout.whole?bindWhole(module):new WebAssembly.Instance(module,{math:Math}).exports;
    const byte = new Uint8Array(e.memory.buffer);
    const word = new Uint32Array(e.memory.buffer);
    const limit = layout.limit;
    const pages = byte.subarray(layout.pageMap, layout.pageMap + (limit >>> 12));
    // Index the whole unsigned 32-bit space, including invalid addresses.
    // The tail above the guest ceiling is zero and never holds CPU state.
    // Bits 0..1 describe this page, bits 2..3 also require the next page.
    const accessStart=layout.pageMap-(1<<20);
    if(limit+4*(layout.hi-layout.lo)>accessStart)throw Error('Dispatch map overlaps access map');
    const access=byte.subarray(accessStart,layout.pageMap);
    function protect(start, size, mode) {
        if (!Number.isInteger(start) || !Number.isInteger(size) || start < 65536 || size <= 0 ||
            start + size > limit || !Number.isInteger(mode) || mode<0 || mode>7 ||
            (mode & 6) === 6) throw RangeError('Bad guest region');
        const first=start>>>12,end=Math.ceil((start+size)/4096);
        pages.fill(mode,first,end);
        const rw=mode&3;
        // Only the two edges can have different neighboring permissions.
        access[first-1]=(pages[first-1]&3)|((pages[first-1]&rw)<<2);
        if(end-first>1)access.fill(rw|(rw<<2),first,end-1);
        access[end-1]=rw|((rw&(pages[end]??0))<<2);
    }
    targets.forEach((va, i) => {
        if (va<layout.lo || va>=layout.hi) throw Error('Invalid dispatch target');
        word[(limit >>> 2) + va-layout.lo] = i+1;
    });
    function mapPE(file) {
        byte.set(file.subarray(0,layout.headers),layout.base);
        protect(layout.base,layout.headers,1);
        for (const s of layout.sections) {
            const n=Math.max(s.end-s.start,s.fileSize);
            if (s.offset+s.fileSize>file.length) throw Error('Short section');
            protect(s.start,n,1|(s.permissions.includes('w')?2:0)|(s.permissions.includes('x')?4:0));
            byte.set(file.subarray(s.offset,s.offset+s.fileSize),s.start);
        }
    }
    return {e,byte,word,pages,protect,mapPE,layout};
}

// A missing VA can select a prebuilt module but never supplies executable
// bytes or a URL. Modules only link once and use disjoint table ranges.
export function coldLoader({e,word,layout},download){
    const cold=layout.cold,stats={loaded:0,blocks:0,ms:0};
    let addresses,lookup;
    const base=layout.limit>>>2;
    async function verified(path,hash){
        const bytes=await download(path);
        const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
        if(Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')!==hash)
            throw Error('Mismatched local build for '+path);
        return bytes;
    }
    async function link(pc){
        if(!cold||pc<layout.lo||pc>=layout.hi||word[base+pc-layout.lo])return false;
        const start=performance.now();
        if(!lookup){
            addresses=new Uint32Array(await verified('/build/cold.bin',cold.sha256));
            const map=new Map();
            let slot=e.blocks.length,i=0;
            for(const [index,m] of cold.modules.entries()){
                if(m.offset!==slot||!Number.isInteger(m.count)||m.count<1||m.count>12000)
                    throw Error('Invalid side module bounds');
                for(let j=0;j<m.count;j++){
                    const va=addresses[i++];
                    if(!va||va<layout.lo||va>=layout.hi||word[base+va-layout.lo]||map.has(va))
                        throw Error('Bad side module address');
                    map.set(va,index);
                }
                slot+=m.count;
            }
            if(i!==addresses.length)throw Error('Side module index length');
            e.blocks.grow(i);
            lookup=map;
        }
        const index=lookup.get(pc);
        if(index===undefined)return false;
        const m=cold.modules[index],first=m.offset-cold.modules[0].offset;
        const bytes=await verified('/build/cold-'+index+'.wasm',m.sha256);
        await WebAssembly.instantiate(bytes,{cpu:e,math:Math});
        for(let i=0;i<m.count;i++)word[base+addresses[first+i]-layout.lo]=m.offset+i;
        stats.loaded++;stats.blocks+=m.count;stats.ms+=performance.now()-start;
        return true;
    }
    return {link,stats};
}
