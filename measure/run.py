"""Run from the game root. Each invocation gets private profile and controls."""
from pathlib import Path
import os, shutil, subprocess, sys

root = Path.cwd()
dest = root/'.bench'/sys.argv[1]
dest.mkdir(mode=0o700)
bin_dir = dest/'native-port'
bin_dir.mkdir()
for name in ['renderer','peloader','play.py']:
    shutil.copy2(root/os.getenv('DSF_BUILD_DIR','.bench/src')/'native-port'/name, bin_dir/name)
for name in ['Driver.exe','Common','Input','Install','Locale','bin','gameconfig.txt',
             'OnlineConfig.ini','orbit_api.ini','media']:
    (dest/name).symlink_to(root/name)
shutil.copy2('actions.ctrl',dest)
shutil.copytree('Ubisoft',dest/'Ubisoft')
env = dict(DSF_TEST='1050 Return 8 1250 Return 8 1550 Return 8 2540 Left_Shift 12 2670 Up 500',
           DSF_SKIP_MOVIES='1', DSF_HIDDEN='1', DSF_MUTE='1', DSF_CAPTURE='shot',
           DSF_CAPTURE_EVERY='50', FIRST_SHOT='2400', STOP_FRAME='2910')
if 'TRACE_FIRST' in os.environ:
    (dest/'trace').mkdir()
    env.update(DSF_TEST=os.environ["DRIVE_KEYS"],FIRST_SHOT='3700',STOP_FRAME=os.environ["TRACE_LAST"],
               TRACE_FIRST=os.environ['TRACE_FIRST'],TRACE_LAST=os.environ['TRACE_LAST'])

if 'NO_VSYNC' in os.environ:
    env['vblank_mode']='0'
    ini=dest/'Ubisoft/Driver San Francisco/graphics.ini'
    settings=ini.read_bytes()
    assert settings.count(b'\nVSync = 1')==1
    ini.write_bytes(settings.replace(b'\nVSync = 1',b'\nVSync = 0'))
    shutil.copy2(ini,dest/'before.ini')
if 'PROFILE' in os.environ:
    env.update(BEGIN='2650',END='2800')
    shutil.copy2('measure/thread_stats.py',bin_dir)
    if 'ALL_THREADS' in os.environ:shutil.copy2('measure/path/profile.py',bin_dir/'thread_stats.py')
    launcher=bin_dir/'play.py'
    old='            serve(parent)'
    assert launcher.read_text().count(old)==1
    launcher.write_text(launcher.read_text().replace(old,
        '            import thread_stats\n'
        '            thread_stats.profile(game,renderer,int(os.environ["BEGIN"]),int(os.environ["END"]))\n'+old))
with (dest/'run.log').open('w') as log:
    print(env,file=log,flush=True)
    result = subprocess.run(['timeout','-k','3','210','python3','native-port/play.py'],
                            cwd=dest,env={**os.environ,**env},stdout=log,stderr=log)
    print(result.returncode,file=log)
