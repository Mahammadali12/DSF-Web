// Independent stereo queues keep movie audio separate from Wwise.
class Mixer extends AudioWorkletProcessor {
  constructor(){
    super();
    this.inputs=[0,1].map(id=>({id,reported:false,ring:new Int16Array(48000),read:0,write:0,
      playing:false,frames:0,underruns:0,peak:0}));
    this.port.onmessage=({data})=>{
      const s=this.inputs[data.stream];
      if(data.end){
        s.end=s.write;
        s.playing=true;
        return;
      }
      s.end=undefined;
      for(const v of new Int16Array(data.pcm,4))s.ring[s.write++%s.ring.length]=v;
      s.read=Math.max(s.read,s.write-s.ring.length);
    };
  }
  process(_,[[left,right]]){
    for(const s of this.inputs){
      if(s.write-s.read>=(s.id?12288:19200))s.playing=true;
      if(!s.playing)continue;
      if(!s.reported){
        s.reported=true;
        this.port.postMessage('playing '+s.id+' at '+sampleRate+' Hz');
      }
      for(let i=0;i<left.length;i++){
        if(s.read+2>s.write){
          s.playing=false;
          if(s.read===s.end){
            this.port.postMessage('ended '+s.id);
            s.reported=false;
            break;
          }
          s.underruns++;
          this.port.postMessage('underrun '+s.id);
          break;
        }
        const l=s.ring[s.read++%s.ring.length], r=s.ring[s.read++%s.ring.length];
        left[i]+=l/32768;
        right[i]+=r/32768;
        s.peak=Math.max(s.peak,Math.abs(l),Math.abs(r));
        s.frames++;
      }
      if(s.frames>=480000){
        this.port.postMessage('stream='+s.id+' frames='+s.frames+' peak='+s.peak+
          ' queued='+((s.write-s.read)/2)+' totalUnderruns='+s.underruns);
        s.frames=0;
        s.peak=0;
      }
    }
    return true;
  }
}
registerProcessor('mixer',Mixer);
