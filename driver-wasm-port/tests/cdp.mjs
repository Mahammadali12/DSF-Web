import assert from 'node:assert/strict';
const origin=process.env.DSF_TEST_ORIGIN||'http://127.0.0.1:5192';
const pages=await (await fetch('http://127.0.0.1:'+(process.env.DSF_TEST_DEBUG||9232)+'/json/list')).json();
const page=pages.find(p=>p.type==='page'&&p.url.startsWith(origin+'/'));
assert(page,'Launch the isolated local Chrome test profile on the selected debugging port');
const socket=new WebSocket(page.webSocketDebuggerUrl);
const pending=new Map();
let id=0;
socket.onmessage=({data})=>{
    const m=JSON.parse(data),job=pending.get(m.id);
    if(job){pending.delete(m.id);if(m.error)job.reject(Error(m.error.message));else job.resolve(m.result)}
};
await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});
function call(method,params={}){
    return new Promise((resolve,reject)=>{
        pending.set(++id,{resolve,reject});
        socket.send(JSON.stringify({id,method,params}));
    });
}
async function evaluate(expression){
    const {result,exceptionDetails}=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(exceptionDetails)throw Error(exceptionDetails.text);
    return result.value;
}
export {origin,socket,call,evaluate};
