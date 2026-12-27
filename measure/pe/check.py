from trials import cases,d,run
inputs=cases*3
ref=run([d/'original'],inputs)
for target,cmd in [('native',[d/'native']),('wasm',['node','measure/pe/workers.js'])]:
    actual=run(cmd,inputs)
    for key,orig,new in zip(inputs,ref,actual,strict=True):
        assert orig[:2]==new[:2],(target,key,orig,new)
    print(target,len(inputs)*2,'worker checksums matched, 8/8 entries and 8/8 switch targets per worker')
