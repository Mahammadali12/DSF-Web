// The PE hash is checked in createProcess. These rows match the moving-model
// thresholds in the existing Driver hook. Never touch the installed files.
const levels=[0.026697,0.00643125,0.00511777,0.000068,0,
              0.03,0.01,0.00025,0,0,0.03,0.01,0.0005,0,0].map(Math.fround);
// The 1.04 low-quality preset already raises the first two thresholds.
const preset=[Math.fround(.26697),Math.fround(.0643125),...levels.slice(2)];
export function lowerModelDetail({word,pages},stats){
    const valid=(p,n,mode=1)=>p>=65536&&!(p&3)&&p+n<=pages.length*4096&&
        (pages[p>>>12]&mode)===mode&&(pages[(p+n-1)>>>12]&mode)===mode;
    if(!valid(0xfe7228,4))return false;
    const root=word[0xfe7228>>>2];
    if(!valid(root,0x338))return false;
    const scene=word[(root+0x334)>>>2];
    if(!valid(scene,0x14))return false;
    const tables=word[(scene+0x10)>>>2];
    if(!valid(tables,500,3))return false;
    const data=new Float32Array(word.buffer,word.byteOffset+tables+200,75);
    const match=[levels,preset].find(row=>row.every((x,i)=>data[5*i]===x));
    if(!match){
        if(stats)stats.detailCheck='unrecognized';
        return false;
    }
    if(stats)stats.detailCheck=match===preset?'low preset':'standard preset';
    levels.forEach((x,i)=>data[5*i]=Math.max(match[i],x*8));
    return true;
}
