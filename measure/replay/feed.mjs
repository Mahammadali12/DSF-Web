// Single producer. A returned slot is the credit to write its next frame.
let next,limit,slots;
onmessage=async ({data})=>{
  try{
    if(data.slots){
      slots=data.slots; next=data.first; limit=next+data.total;
      for(let i=0;i<slots.length;i++)produce(i);
    }else produce(data.slot);
  }catch(e){postMessage({error:String(e)})}
};
async function produce(slot){
  const id=next++;
  if(id>=limit)return;
  try{
    const res=await fetch(id+'.bin');
    if(!res.ok)throw Error('missing frame '+id);
    const data=new Uint8Array(await res.arrayBuffer());
    new Uint8Array(slots[slot]).set(data);
    postMessage({slot,id,length:data.length});
  }catch(e){postMessage({error:String(e)})}
}
