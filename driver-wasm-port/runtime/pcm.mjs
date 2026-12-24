// Read the secondary DirectSound ring written by the original game.
class PCMOutput extends AudioWorkletProcessor {
    constructor(){
        super();
        this.sources=new Map();
        this.port.onmessage=({data:m})=>{
            if(m.remove){this.sources.delete(m.id);return}
            const control=new Int32Array(m.control);
            this.sources.set(m.id,{control,data:new Int16Array(m.data),index:Atomics.load(control,0),step:m.rate/sampleRate});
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
                left[i]+=data[pos]*gain;right[i]+=data[pos+1]*gain;
                source.index+=step;
            }
        }
        return true;
    }
}
registerProcessor('driver-pcm',PCMOutput);
