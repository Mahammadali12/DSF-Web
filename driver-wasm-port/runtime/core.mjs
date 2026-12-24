// One immutable PE identity per module. No evaluation of guest bytes as JS.
export const regs = ['eax','ecx','edx','ebx','esp','ebp','esi','edi','flags'];
export function bind(module, layout, targets) {
    const e = new WebAssembly.Instance(module,{math:Math}).exports;
    const byte = new Uint8Array(e.memory.buffer);
    const word = new Uint32Array(e.memory.buffer);
    const limit = layout.limit;
    const pages = byte.subarray(layout.pageMap, layout.pageMap + (limit >>> 12));
    function protect(start, size, mode) {
        if (!Number.isInteger(start) || !Number.isInteger(size) || start < 65536 || size <= 0 ||
            start + size > limit || (mode & 6) === 6) throw RangeError('Bad guest region');
        pages.fill(mode,start >>> 12,Math.ceil((start+size)/4096));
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
