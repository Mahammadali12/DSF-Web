"""Direct Wasm only. Diagnostic runs are never scored as gate trials."""
import csv, hashlib, json, math, statistics, subprocess, sys, time
from pathlib import Path
import browser as b
from trial import d

hooks = """
const diag={frames:[],events:[],origin:performance.timeOrigin};
for (const e of ['blur','focus','visibilitychange','pagehide','pageshow'])
    addEventListener(e,()=>diag.events.push([performance.now(),e,document.visibilityState]));
const raf=window.requestAnimationFrame.bind(window);
window.requestAnimationFrame=callback=>raf(time=>{
    if (Number.isInteger(Module.framesDone))
        diag.frames[Module.framesDone]={start:performance.now(),focus:document.hasFocus()};
    callback(time);
});
function hook(proto,method) {
    const orig=proto[method];
    proto[method]=function(...args) {
        const f=diag.frames[Module.framesDone];
        if (!f) return orig.apply(this,args);
        const t=performance.now();
        const v=orig.apply(this,args);
        const end=performance.now();
        if (method==='getBoundingClientRect') f.verify=t;
        if (method==='readPixels') { f.read=t; f.end=end; }
        if (end-t>25) diag.events.push([t,method,end-t,Module.framesDone-12]);
        return v;
    };
}
hook(HTMLCanvasElement.prototype,'getBoundingClientRect');
for (const name of ['readPixels','getParameter','getError','drawArrays','drawElements',
                    'bufferSubData','clear','bindFramebuffer','flush'])
    hook(WebGL2RenderingContext.prototype,name);
"""
def fullscreen():
    # A native Wayland surface also covers window decorations and takes focus.
    import gi
    gi.require_version("Gtk","4.0")
    from gi.repository import GLib,Gtk
    app=Gtk.Application()
    def show(app):
        w=Gtk.ApplicationWindow(application=app)
        w.set_child(Gtk.Label(label='Direct Wasm focus test — closes automatically in 12 seconds'))
        w.fullscreen()
        w.present()
        GLib.timeout_add(12000,app.quit)
    app.connect('activate',show)
    for _ in range(120):
        if 'Top Down Lights — standalone check' in subprocess.check_output(['wmctrl','-lG'],text=True):
            time.sleep(.9)
            app.run([])
            return
        time.sleep(.05)
    raise RuntimeError('benchmark window unavailable')

def cover():
    # Separate temporary window for the negative control. Cover only the test
    # window. No synthetic input, minimizing, changing focus flags or DPMS.
    import tkinter as tk
    root=tk.Tk()
    root.withdraw()
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        for line in subprocess.check_output(['wmctrl','-lG'],text=True).splitlines():
            if 'Top Down Lights — standalone check' in line:
                x,y,w,h=map(int,line.split()[2:6])
                if w<800 or h<450:continue
                root.overrideredirect(True)
                root.geometry(f'{w}x{h}+{x}+{y}')
                root.configure(bg='#182230')
                tk.Label(root,text='Direct Wasm occlusion control\nCloses automatically in 12 seconds',
                         font=('Sans',18),fg='white',bg='#182230').pack(expand=True)
                root.after(900,root.deiconify)
                root.after(900,root.lift)
                root.after(12900,root.destroy)
                root.mainloop()
                return
        time.sleep(.05)
    raise RuntimeError('benchmark window unavailable')

def report(label,r):
    samples=r['samples']
    active,interval=zip(*samples)
    print(label,len(samples),'active mean %.5f p95 %.5f interval p95 %.5f max %.5f'%(
        statistics.mean(active),sorted(active)[math.ceil(.95*len(samples))-1],
        sorted(interval)[math.ceil(.95*len(samples))-1],max(interval)),
        'active >1s',sum(a>1000 for a in active))
    if 'diag' in r:
        frames=r['diag']['frames'][12:-1]
        assert len(frames)==len(samples)
        print('events',r['diag']['events'][:30])
    with (d/(label+'-samples.csv')).open('w') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow('frame active_ms interval_ms after_active_ms focus start_ms to_verify_ms to_read_ms read_ms'.split())
        for i,(a,t) in enumerate(samples):
            row=[i,a,t,t-a]
            if 'diag' in r:
                q=frames[i]
                row.extend([int(q['focus']),q['start'],q['verify']-q['start'],
                            q['read']-q['start'],q['end']-q['read']])
            row=[round(v,5) for v in row]
            out.writerow(row)
            if t>100:print(*row)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='fullscreen':
        fullscreen()
    elif mode=='window':
        cover()
    elif mode=='report':
        for label in sys.argv[2:]:
            report(label,json.loads((d/(label+'.json')).read_text()))
    else:
        assert mode in ('covered','occluded','visible')
        label='diagnostic-'+mode
        assert not (d/(label+'.json')).exists()
        digest=hashlib.sha256((d/'web/direct.wasm').read_bytes()).hexdigest()
        print('direct.wasm',digest,flush=True)
        assert digest=='7cf368df390bba3bd7ecb91db34800a752b0c7c189066081edae286a45f6b331'
        b.page=b.page.replace('var Module=',hooks+'var Module=').replace('{status,output','{diag,status,output')
        win=subprocess.Popen([sys.executable,__file__,'window' if mode=='covered' else 'fullscreen']) if mode!='visible' else None
        try:
            r=b.browser('direct',label,False,120)
        finally:
            if win:assert win.wait(timeout=22)==0
        report(label,r)
        if mode=='visible':
            assert all(f['focus'] for f in r['diag']['frames'][:-1])
            assert max(t for a,t in r['samples'])<1000
