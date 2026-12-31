// Read the secondary DirectSound ring written by the original game.
class PCMOutput extends AudioWorkletProcessor {
    constructor(){
        super();
        this.sources=new Map();
        this.ring=new Int16Array(2*2*48000);
        this.read=this.write=this.peak=this.frames=this.underruns=0;
        this.checked=this.repeats=0;
        this.port.onmessage=({data:m})=>{
            if(m.end){
                this.write=Math.max(this.read,this.write-(m.trim||0));
                this.end=this.write;
                return;
            }
            if(m.movie){
                this.end=undefined;
                for(const sample of new Int16Array(m.movie))this.ring[this.write++%this.ring.length]=sample;
                this.read=Math.max(this.read,this.write-this.ring.length);
                if(this.write-this.read>=12800)this.playing=true;
                return;
            }
            if(m.remove){this.sources.delete(m.id);return}
            const control=new Int32Array(m.control);
            const versions=m.versions&&new Int32Array(m.versions);
            this.sources.set(m.id,{control,data:new Int16Array(m.data),index:Atomics.load(control,0),step:m.rate/sampleRate,
                versions,seen:versions&&new Int32Array(versions.length),region:-1});
        };
    }
    process(inputs,outputs){
        const [left,right]=outputs[0];
        for(const source of this.sources.values()){
            const {control,data,step}=source;
            const active=Atomics.load(control,1);
            if(!active)continue;
            const volume=Atomics.load(control,2);
            const gain=volume<=-10000?0:10**(volume/2000)/32768;
            for(let i=0;i<left.length;i++){
                if(source.index>=data.length/2){
                    if(active===1){Atomics.store(control,1,0);break}
                    source.index%=data.length/2;
                }
                const pos=2*Math.floor(source.index);
                if(source.versions&&source.region!==(pos>>>8)){
                    const region=source.region=pos>>>8;
                    const version=Atomics.load(source.versions,region);
                    if(version&&source.seen[region]){
                        this.checked++;
                        if(version===source.seen[region])this.repeats++;
                    }
                    source.seen[region]=version;
                }
                left[i]+=data[pos]*gain;right[i]+=data[pos+1]*gain;
                source.index+=step;
            }
        }
        if(this.end>this.read)this.playing=true;
        for(let i=0;i<left.length;i++){
            if(this.playing){
                if(this.read===this.write){
                    if(this.read!==this.end)this.underruns++;
                    this.playing=false;
                }else{
                    left[i]+=this.ring[this.read++%this.ring.length]/32768;
                    right[i]+=this.ring[this.read++%this.ring.length]/32768;
                }
            }
            this.peak=Math.max(this.peak,Math.abs(left[i]),Math.abs(right[i]));
        }
        this.frames+=left.length;
        if(this.frames>=sampleRate*5){
            this.port.postMessage({event:'audio',frames:this.frames,peak:this.peak,
                movieUnderruns:this.underruns,dsChecks:this.checked,dsRepeats:this.repeats,
                sources:this.sources.size,sampleRate});
            this.frames=this.peak=0;
        }
        return true;
    }
}
registerProcessor('driver-pcm',PCMOutput);
