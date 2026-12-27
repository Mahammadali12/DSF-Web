"""Three fresh process groups per precision. Compare both lanes on every row."""
from trials import d,cases,run
from statistics import median
import sys
modes=['strict','plain','context','slots','fast']
def commands(mode):
    return [('native',[d/('native' if mode=='strict' else 'native-'+mode)]),
            ('wasm',['node','measure/pe/workers.js','lift' if mode=='strict' else mode])]
def measure(inputs,cmd):
    return run(['taskset','-c','1,2,3',*cmd],inputs)
def compare(inputs,ref,actual,label):
    errors=0
    for i,(key,a,b) in enumerate(zip(inputs,ref,actual,strict=True)):
        for lane in (0,1):
            if a[lane]!=b[lane]:
                errors+=1
                print('DIFF',label,'row',i,'%04x %u %u'%key,'lane',lane,a[lane],b[lane])
    return errors

def ablation():
    errors=0
    for cw in (127,639):
        # Check both the original test cases and additional out-of-sample seeds.
        inputs=[x for x in cases if x[0]==cw]*3
        inputs+=[(cw,n,s) for n in (2,17,65,192) for s in (0,1,101,0x80000000,0xffffffff)]
        inputs+=[(cw,128,1234)]*12
        original=measure(inputs,[d/'original'])
        refs={}
        for mode in modes:
            for arch,cmd in commands(mode):
                actual=measure(inputs,cmd)
                if mode=='strict':refs[arch]=actual
                errors+=compare(inputs,original if mode=='strict' else refs[arch],actual,mode+' '+arch)
                ns=[x[2] for x in actual[-9:]]
                print('%04x'%cw,arch,mode,*actual[-1][:2],*ns,'median',median(ns),flush=True)
        print('checked',len(inputs)*2,'outputs per variant per target')
    print('differences',errors)
    return errors

def gate():
    errors=0
    for trial in range(1,4):
        for cw in (127,639):
            inputs=[x for x in cases if x[0]==cw]*3+[(cw,128,1234)]*12
            for arch,cmd in [('original',[d/'original']),*commands('fast')]:
                data=measure(inputs,cmd)
                ns=[x[2] for x in data[-9:]]
                if arch=='original':
                    ref=data
                    base=median(ns)
                errors+=compare(inputs,ref,data,arch)
                ratio=median(ns)/base
                errors+=int(ratio>5)
                print(trial,'%04x'%cw,arch,*data[-1][:2],*ns,'median',median(ns),'ratio %.4f'%ratio,flush=True)
    print('FAIL' if errors else 'PASS','errors',errors)
    return errors
if __name__=='__main__':
    sys.exit(bool({'ablation':ablation,'gate':gate}[sys.argv[1]]()))
