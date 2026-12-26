// Choose two screenshots showing uninterrupted driving with visible motion.
// Usage: node tests/measure.mjs 11 16 [build/first-drive]
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const [start,end,dir='build']=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(dir+'/'+file+'.json'));
const [a,b]=[start,end].map(i=>read('navigation-'+i).r);
assert(a.blocks<b.blocks&&a.video.closed>=3&&a.video.closed===a.video.opened&&
       a.video.opened===b.video.opened,'Choose a continuous non-movie window');
const scene=read('scene-samples').filter(([,hash,n])=>n>=a.blocks&&n<b.blocks);
assert(scene.length>=2,'Not enough visible frames');
const times=scene.slice(1).map(([t],i)=>t-scene[i][0]).sort((a,b)=>a-b);
const n=times.length,total=scene.at(-1)[0]-scene[0][0];
const distinct=new Set(scene.map(s=>s[1])).size;
const changes=scene.slice(1).filter((s,i)=>s[1]!==scene[i][1]).length;
const delta=k=>(b[k]-a[k])/n;
const results={blocks:[a.blocks,b.blocks],frames:scene.length,distinct,seconds:total/1000,
    updatesPerSecond:n*1000/total,changedPerSecond:changes*1000/total,
    p95:times[Math.ceil(n*.95)-1],p99:times[Math.ceil(n*.99)-1],max:times.at(-1),
    over100:times.filter(t=>t>100).length,perInterval:{
        blocks:delta('blocks'),apiCalls:delta('apiCalls'),wasmMs:delta('wasmMs'),apiMs:delta('apiMs'),
        draws:(b.graphics.draws-a.graphics.draws)/n,
        threads:Object.fromEntries(b.scheduler.threads.map(t=>[t.id,
            (t.blocks-(a.scheduler.threads.find(v=>v.id===t.id)?.blocks||0))/n]))}};
console.log(JSON.stringify(results,null,2));
