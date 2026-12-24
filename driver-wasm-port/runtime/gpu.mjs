// WebGPU presentation of the guest Bink Y/Cr/Cb texture uploads.
// A video submission is never counted as a scene or gameplay frame.
const source=`
struct Output {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f
};
@vertex fn vs(@builtin(vertex_index) index: u32) -> Output {
    let uv=vec2f(f32((index<<1u)&2u), f32(index&2u));
    return Output(vec4f(uv*vec2f(2.,-2.)+vec2f(-1.,1.),0.,1.),uv);
}
@group(0) @binding(0) var sampleLinear: sampler;
@group(0) @binding(1) var luma: texture_2d<f32>;
@group(0) @binding(2) var redDifference: texture_2d<f32>;
@group(0) @binding(3) var blueDifference: texture_2d<f32>;
@fragment fn fs(input: Output)->@location(0) vec4f {
    let y=(textureSample(luma,sampleLinear,input.uv).r*255.-16.)/219.;
    let cr=(textureSample(redDifference,sampleLinear,input.uv).r*255.-128.)/224.;
    let cb=(textureSample(blueDifference,sampleLinear,input.uv).r*255.-128.)/224.;
    return vec4f(y+1.402*cr,y-0.344136*cb-0.714136*cr,y+1.772*cb,1.);
}`;
export async function videoOutput(canvas){
    const adapter=await navigator.gpu?.requestAdapter();
    if(!adapter)throw Error('No WebGPU adapter');
    const device=await adapter.requestDevice();
    const context=canvas.getContext('webgpu'),format=navigator.gpu.getPreferredCanvasFormat();
    context.configure({device,format,alphaMode:'opaque'});
    const module=device.createShaderModule({code:source,label:'Bink planar 4:2:0'});
    const pipeline=await device.createRenderPipelineAsync({layout:'auto',
        vertex:{module,entryPoint:'vs'},fragment:{module,entryPoint:'fs',targets:[{format}]}});
    const sampler=device.createSampler({magFilter:'linear',minFilter:'linear'});
    const stats={adapter:adapter.info.vendor+' '+adapter.info.architecture,submissions:0,submitMs:0,completed:0};
    let textures=[],group;
    device.onuncapturederror=e=>{stats.error=e.error.message};
    device.lost.then(info=>{stats.error=info.message||'Device lost'});
    function video(w,h,bytes,planes){
        const start=performance.now();
        if(textures[0]?.width!==w||textures[0].height!==h){
            textures.forEach(t=>t.destroy());
            textures=[0,1,2].map(i=>device.createTexture({
                size:i?[Math.ceil(w/2),Math.ceil(h/2)]:[w,h],format:'r8unorm',
                usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST}));
            group=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[
                {binding:0,resource:sampler},...textures.map((t,i)=>({binding:i+1,resource:t.createView()}))]});
        }
        textures.forEach((texture,i)=>{
            const plane=planes[i],size=(texture.height-1)*plane.pitch+texture.width;
            device.queue.writeTexture({texture},bytes.subarray(plane.p,plane.p+size),{bytesPerRow:plane.pitch},
                                      [texture.width,texture.height]);
        });
        const encoder=device.createCommandEncoder();
        const pass=encoder.beginRenderPass({colorAttachments:[{
            view:context.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store',clearValue:[0,0,0,1]}]});
        pass.setPipeline(pipeline);pass.setBindGroup(0,group);pass.draw(3);pass.end();
        device.queue.submit([encoder.finish()]);
        stats.submissions++;stats.submitMs+=performance.now()-start;
        device.queue.onSubmittedWorkDone().then(()=>{stats.completed++});
    }
    return {video,stats};
}
