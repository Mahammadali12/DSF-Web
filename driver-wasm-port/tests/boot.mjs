import {boot} from './host.mjs';
import {writeFileSync} from 'node:fs';
const cpu=await boot();
const result=await cpu.execute(60000000);
console.log(result);
writeFileSync('build/boot.json',JSON.stringify(result,null,2));
