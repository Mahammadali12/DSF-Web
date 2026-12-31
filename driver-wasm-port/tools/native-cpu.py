"""Run an isolated uncapped native PE drive. Sample OS process CPU clocks at FLIP."""
from pathlib import Path
import argparse
import hashlib
import os
import runpy
import socket
import struct
import subprocess
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[2]
PORT=ROOT/'native-port'
fixture=runpy.run_path(str(Path(__file__).with_name('free-drive.py')))
play=fixture['play']
# No game files, native loader code or normal renderer binaries are edited.
# Only the temporary renderer observes process clocks and feeds the trace.
instrument=r"""
    static clockid_t gameClock;
    static FILE *metrics=nullptr;
    static unsigned drive=0,shift=0;
    if(!metrics){
        if(clock_getcpuclockid(atoi(getenv("GAME_PID")),&gameClock))abort();
        metrics=fopen(getenv("CPU_LOG"),"w");
        if(!metrics)abort();
        fprintf(metrics,"frame\twall_ns\tgame_ns\trender_ns\tdraws\tinterval\tdrive\n");
        fprintf(stderr,"[cpu] drawable %dx%d swap %d\n",w,h,SDL_GL_GetSwapInterval());
    }
    auto stamp=[](clockid_t id){
        struct timespec t;
        if(clock_gettime(id,&t))abort();
        return t.tv_sec*1000000000LL+t.tv_nsec;
    };
    auto orange=[](int left,int top,int width,int height){
        std::vector<unsigned char> rgba(width*height*4);
        glReadPixels(left,h-top-height,width,height,GL_RGBA,GL_UNSIGNED_BYTE,rgba.data());
        int total=0;
        for(int i=0;i<width*height*4;i+=4)
            if(rgba[i]>205&&rgba[i+1]>110&&rgba[i+1]<210&&rgba[i+2]<95)total++;
        return total;
    };
    if(shift&&frame==shift+8)keyboard(SDL_SCANCODE_LSHIFT,false);
    if(!drive&&frame>=2960&&frame%10==0&&drawsThisFrame>300){
        if(orange(980,631,180,19)>800){
            drive=frame;
            keyboard(SDL_SCANCODE_LSHIFT,false);
            fprintf(stderr,"[cpu] driving %u\n",frame);
        }else if(frame>shift+80&&orange(1037,413,107,91)>230){
            shift=frame;
            keyboard(SDL_SCANCODE_LSHIFT,true);
            fprintf(stderr,"[cpu] selector %u\n",shift);
        }
    }
    if(drive){
        switch(frame-drive){
          case 0:case 300:case 540:case 780:case 1020:keyboard(SDL_SCANCODE_UP,true);break;
          case 120:case 360:case 600:case 840:case 1080:keyboard(SDL_SCANCODE_UP,false);break;
        }
    }
    long long wall=stamp(CLOCK_MONOTONIC),game=stamp(gameClock),render=stamp(CLOCK_PROCESS_CPUTIME_ID);
    fprintf(metrics,"%u\t%lld\t%lld\t%lld\t%u\t%d\t%u\n",frame,wall,game,render,drawsThisFrame,SDL_GL_GetSwapInterval(),drive);
    if(frame%60==0)fflush(metrics);
    if((drive&&frame==drive+1200)||frame>=7500){
        fclose(metrics);
        exit(drive?0:3);
    }
"""
def build(dest):
    src=(PORT/'renderer.cpp').read_text()
    # Keep swap interval zero even after the menu navigation script ends.
    reset='if(!replay.empty()&&frame==replay.back().first)SDL_GL_SetSwapInterval(1);'
    marker='    static const unsigned stopCapture='
    if src.count(reset)!=1 or src.count(marker)!=1:raise ValueError('Unknown renderer')
    src=src.replace(reset,'').replace(marker,instrument+'\n'+marker)
    (dest/'cpu.cpp').write_text('#include <time.h>\n'+src)
    subprocess.run(['g++','-std=c++17','-O2','-I',PORT,'cpu.cpp','-o','cpu','-lSDL2','-lGL'],cwd=dest,check=True)

def run(out,exe):
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=out) as d:
        dest=Path(d)
        fixture['prepare'](dest)
        ini=dest/'Ubisoft/Driver San Francisco/graphics.ini'
        settings=dict(line.split(' = ',1) for line in ini.read_text().splitlines() if ' = ' in line)
        if settings['VSync']!='0' or settings['PreciseVSync']!='0':raise ValueError('VSync')
        print('graphics',settings,'seed',hashlib.sha256((dest/fixture['browser'].SAVE).read_bytes()).hexdigest(),flush=True)
        env=dict(os.environ,DSF_TEST='1050 Return 8 1250 Return 8 1550 Return 8 2650 Return 12 2770 Return 12 2890 Return 12',
                 DSF_HIDDEN='1',DSF_CAPTURE=str(out/'shot'),DSF_CAPTURE_EVERY='120',__GL_SYNC_TO_VBLANK='0',
                 vblank_mode='0',CPU_LOG=str(out/'frames.tsv'))
        env.pop('DSF_MUTE',None)
        r,w=os.pipe()
        os.set_blocking(w,False)
        worker=threading.Thread(target=play.mixer,args=(os.fdopen(r,'rb'),),daemon=True)
        worker.start()
        parent,child=socket.socketpair()
        host,client=socket.socketpair()
        game=renderer=None
        try:
            with parent,child,host,client:
                parent.sendall(struct.pack('<4sII',b'BIK2',w,0))
                host.sendall(b'DGL1')
                game=subprocess.Popen([PORT/'peloader'],cwd=dest,stdin=child,stdout=client,pass_fds=(w,),env=env)
                child.close();client.close()
                os.close(w);w=None
                renderer=subprocess.Popen([exe],cwd=dest,stdin=host,env=dict(env,GAME_PID=str(game.pid)))
                host.close()
                rc=renderer.wait(timeout=360)
                if rc:raise RuntimeError(f'renderer exit {rc}')
        finally:
            if w is not None:os.close(w)
            play.stop(game);play.stop(renderer)
            worker.join(2)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--build-only',action='store_true')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        build(Path(d))
        if not args.build_only:run(args.out.resolve(),Path(d)/'cpu')
