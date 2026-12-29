"""Loopback-only DGL2 relay. One authorized tab, one local game, bounded frame queue."""
import asyncio
import contextlib
import fcntl
import json
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import threading

from aiohttp import web, WSMsgType

ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT/'driver-wasm-port'
ASSETS = {
    '/': PORT/'html/index.html',
    '/renderer-worker.mjs': PORT/'worker/renderer-worker.mjs',
    '/pcm.mjs': PORT/'worker/pcm.mjs',
    '/movie-worker.mjs': PORT/'worker/movie-worker.mjs',
    '/movies.mjs': PORT/'build/renderer/movies.mjs',
    '/movies.wasm': PORT/'build/renderer/movies.wasm',
    '/host.mjs': PORT/'build/renderer/host.mjs',
    '/host.wasm': PORT/'build/renderer/host.wasm',
}
SAVE = Path('Ubisoft/Driver San Francisco/player/savegames/autosave.dat')
SIZE = 19704
INPUT = 544
TIMING = struct.Struct('<IIdd')
LENGTH = struct.Struct('<I')


def prepare(dest):
    for name in ('Driver.exe','Common','Input','Install','Locale','bin',
                 'gameconfig.txt','OnlineConfig.ini','orbit_api.ini','media'):
        (dest/name).symlink_to(ROOT/name)
    shutil.copy2(ROOT/'actions.ctrl', dest)
    shutil.copytree(ROOT/'Ubisoft', dest/'Ubisoft')
    path = dest/'Ubisoft/Driver San Francisco/graphics.ini'
    path.write_bytes(path.read_bytes().replace(b'\nVSync = 1', b'\nVSync = 0'))


async def send_frames(reader, ws, sizes, out, settings):
    frame=0
    while True:
        parts=[]
        total=0
        while True:
            size, = LENGTH.unpack(await reader.readexactly(4))
            if not size:
                break
            total+=size
            if total>512<<20:
                raise RuntimeError('oversized frame')
            parts.append(await reader.readexactly(size))
        frame+=1
        if settings['test'] and frame%15==0 and (out/'keys').exists():
            script=(out/'keys').read_text()
            (out/'keys').unlink()
            print('[input]',frame,script,flush=True)
            await ws.send_json({'keys':script,'frame':frame})
        await sizes.put(total)
        await ws.send_bytes(b''.join(parts))
        if frame==settings['stop']:
            return


def thread_times(pid):
    readings={}
    for task in Path(f'/proc/{pid}/task').glob('*'):
        try:
            fields=(task/'stat').read_text().rsplit(')',1)[1].split()
            readings[task.name]=int(fields[11])+int(fields[12])
        except FileNotFoundError:
            continue
    return readings


async def checkpoints(sock, ws, save, committed):
    loop=asyncio.get_running_loop()
    sock.setblocking(False)
    while await loop.sock_recv(sock,1):
        data=save.read_bytes()
        if len(data)!=SIZE:
            raise RuntimeError('invalid native checkpoint')
        committed.clear()
        await ws.send_bytes(b'SYNC'+data)
        await asyncio.wait_for(committed.wait(),15)
        print('[profile] committed',len(data),hashlib.sha256(data).hexdigest(),flush=True)
        await loop.sock_sendall(sock,b'\1')


async def frames(reader, ws, game, out, committed, settings):
    # Each input reply lets the game produce exactly one further frame.
    # Reading the socket while a draw is pending avoids blocking the PE on
    # its small socket buffer midway through geometry serialization.
    stop=settings['stop']
    sizes=asyncio.Queue(maxsize=2)
    game.write(bytes(INPUT*2))
    producer=asyncio.create_task(send_frames(reader,ws,sizes,out,settings))
    async def receive():
        start=None
        with (out/'frames.tsv').open('w',buffering=1) as log:
            print('frame\tdraws\ttime_ms\tcpu_ms\tbytes',file=log)
            for frame in range(1,1<<31):
                msg=await ws.receive()
                while msg.type==WSMsgType.TEXT:
                    if msg.data=='committed':
                        committed.set()
                        msg=await ws.receive()
                        continue
                    if not msg.data.startswith('log '):
                        raise RuntimeError(msg.data[:1024])
                    print('[browser]',msg.data[4:1028],flush=True)
                    msg=await ws.receive()
                if msg.type!=WSMsgType.BINARY:
                    if stop:
                        raise RuntimeError(f'browser disconnected before frame {frame}')
                    return
                if len(msg.data)!=INPUT+TIMING.size:
                    raise RuntimeError('bad input packet')
                number,draws,stamp,cpu=TIMING.unpack_from(msg.data,INPUT)
                if number!=frame:
                    raise RuntimeError(f'frame mismatch {number} vs {frame}')
                total=await sizes.get()
                game.write(msg.data[:INPUT])
                await game.drain()
                print(number,draws,stamp,cpu,total,sep='\t',file=log)
                if frame%120==0:
                    print(f'[live] frame={frame} draws={draws} cpu={cpu:.2f} bytes={total}',flush=True)
                if frame==settings['begin']:
                    start=stamp
                finished=frame==stop or (start and stamp-start>=settings['duration']*1000)
                if frame%300==0 and settings['test']:
                    with (out/'threads.jsonl').open('a') as f:
                        print(json.dumps([frame,stamp,thread_times(settings['pid'])]),file=f)
                if finished or (settings['test'] and frame%15==0 and (out/'stop').exists()):
                    await ws.send_str('stop')
                    return
    consumer=asyncio.create_task(receive())
    try:
        done,_=await asyncio.wait([producer,consumer],return_when=asyncio.FIRST_COMPLETED)
        if producer in done:
            producer.result()
        await consumer
    finally:
        for task in (producer,consumer):
            task.cancel()
        await asyncio.gather(producer,consumer,return_exceptions=True)


async def relay_movies(sock, channel):
    reader, writer = await asyncio.open_connection(sock=sock)
    sizes = {}
    try:
        while True:
            header = await reader.readexactly(16)
            op, ident, arg, muted = struct.unpack('<4I', header)
            ws = await asyncio.wait_for(asyncio.shield(channel), 30)
            if op == 1 and 44 <= arg <= 256<<20:
                data = await reader.readexactly(arg)
                w,h,_,_,flags = struct.unpack_from('<5I', data, 20)
                sizes[ident] = w*h*(2 if flags&0x100000 else 1)+2*((w+1)//2)*((h+1)//2)
                await ws.send_bytes(header+data)
            elif op == 2 and ident in sizes:
                await ws.send_bytes(header)
                result = await ws.receive(timeout=30)
                if result.type!=WSMsgType.BINARY or len(result.data) not in (0,sizes[ident]):
                    raise RuntimeError('invalid Bink frame')
                writer.write(LENGTH.pack(int(bool(result.data))))
                writer.write(result.data)
                await writer.drain()
            elif op == 3 and ident in sizes:
                await ws.send_bytes(header)
                del sizes[ident]
                print('[movie] closed',ident,flush=True)
            else:
                raise RuntimeError('bad movie request')
    finally:
        writer.close()


async def session(ws, dest, out, api, channels):
    mode = 0 if os.getenv('DSF_SKIP_MOVIES') else 2 if os.getenv('DSF_SKIP_LOGOS') else 1
    wasm_movies = bool(mode and ASSETS['/movies.wasm'].exists())
    settings = dict(autoShift=bool(os.getenv('DSF_TEST_SHIFT')),begin=int(os.getenv('DSF_BEGIN','0')),duration=int(os.getenv('DSF_DURATION','300')),
                    movies=wasm_movies, test=os.getenv('DSF_TEST',''), stop=int(os.getenv('DSF_STOP','0')),
                    every=int(os.getenv('DSF_CAPTURE_EVERY','0')), mute=bool(os.getenv('DSF_MUTE')))
    (out/'settings.json').write_text(json.dumps(settings,indent=2))
    await ws.send_json(settings)
    msg = await ws.receive()
    if msg.type != WSMsgType.BINARY or len(msg.data) not in (0,SIZE):
        raise RuntimeError('invalid startup save or failed browser initialization')
    save = dest/SAVE
    save.parent.mkdir(parents=True,exist_ok=True)
    if msg.data:
        save.write_bytes(msg.data)
        print('[profile] browser load',len(msg.data),hashlib.sha256(msg.data).hexdigest(),flush=True)
    elif save.exists() and save.stat().st_size==SIZE:
        data=save.read_bytes()
        print('[profile] seed',len(data),hashlib.sha256(data).hexdigest(),flush=True)
        await ws.send_bytes(b'SAVE'+data)
    r,w = os.pipe()
    with contextlib.suppress(OSError):
        fcntl.fcntl(w,fcntl.F_SETPIPE_SZ,131072)
    os.set_blocking(w,False)
    host,client = socket.socketpair()
    movies,child = socket.socketpair()
    profile,notify = socket.socketpair()
    game = writer = None
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=64)

    def audio(stream,data):
        if not queue.full():
            queue.put_nowait(stream+data)

    async def pump():
        # The main page can keep feeding Web Audio even when the graphics
        # worker blocks on a newly linked shader or a texture upload.
        sound = await asyncio.shield(channels['/audio'])
        while True:
            await sound.send_bytes(await queue.get())

    def read_pcm():
        data = os.read(r,8192)
        if not data:
            loop.remove_reader(r)
        elif not settings['mute']:
            audio(b'PCM0',data)

    def movie_audio(data):
        if not settings['mute']:
            loop.call_soon_threadsafe(audio,b'PCM1',data)

    tasks = [asyncio.create_task(pump())]
    loop.add_reader(r,read_pcm)
    try:
        with client,child,notify,(out/'game.log').open('wb') as log:
            movies.sendall(struct.pack('<4sII',b'BIK2',w,mode))
            host.sendall(struct.pack('<4sI',b'DGL2',notify.fileno()))
            game = subprocess.Popen([ROOT/'native-port/peloader'],cwd=dest,
                                    stdin=child,stdout=client,stderr=log,pass_fds=(w,notify.fileno()))
        os.close(w)
        w = None
        if wasm_movies:
            tasks.append(asyncio.create_task(relay_movies(movies,channels['/movies'])))
        else:
            thread = threading.Thread(target=api.serve,args=(movies,movie_audio),daemon=True)
            thread.start()
        reader,writer = await asyncio.open_connection(sock=host,limit=1<<20)
        settings['pid']=game.pid
        committed=asyncio.Event()
        tasks.append(asyncio.create_task(checkpoints(profile,ws,save,committed)))
        render=asyncio.create_task(frames(reader,ws,writer,out,committed,settings))
        tasks.append(render)
        done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        await render
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        api.stop(game)
        if writer:
            writer.close()
        host.close()
        profile.close()
        movies.close()
        loop.remove_reader(r)
        os.close(r)
        if w is not None:
            os.close(w)


async def launch(api, test_profile=None):
    if not os.getenv('DSF_SKIP_MOVIES') and not ASSETS['/movies.wasm'].exists() and not shutil.which('ffmpeg'):
        raise RuntimeError('Build the Bink decoder or set DSF_SKIP_MOVIES=1')
    if not ASSETS['/host.wasm'].exists():
        raise RuntimeError('Run driver-wasm-port/renderer/build.sh first')
    port = int(os.environ['DSF_WS_PORT'])
    token = secrets.token_urlsafe(24)
    out = ROOT/'.bench'/os.getenv('DSF_RUN','browser-'+secrets.token_hex(4))
    if not out.resolve().is_relative_to((ROOT/'.bench').resolve()):
        raise ValueError('DSF_RUN must be below .bench')
    out.mkdir(mode=0o700,parents=True)
    done = asyncio.get_running_loop().create_future()
    channels = {p: asyncio.get_running_loop().create_future() for p in ('/movies','/audio')}
    started = False
    async def page(req):
        if req.host != address or req.path not in ASSETS:
            raise web.HTTPNotFound()
        return web.FileResponse(ASSETS[req.path],headers={'Cache-Control':'no-store',
            'Cross-Origin-Opener-Policy':'same-origin','Cross-Origin-Embedder-Policy':'require-corp',
            'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY'})

    def allowed(req):
        return (req.host==address and req.headers.get('Origin')==origin and
                secrets.compare_digest(req.query.get('key',''),token))

    async def shot(req):
        if not allowed(req) or not req.match_info['frame'].isdecimal():
            raise web.HTTPForbidden()
        try:
            data=await req.read()
        except ConnectionResetError:
            # Stop may close the test tab with a PNG upload in flight.
            return web.Response(status=400)
        if not data.startswith(b'\x89PNG\r\n\x1a\n'):
            raise web.HTTPBadRequest()
        path=out/(req.match_info['frame']+'.png')
        pending=path.with_suffix('.part')
        pending.write_bytes(data)
        pending.replace(path)
        return web.Response(status=204)

    async def auxiliary(req):
        channel=channels[req.path]
        if channel.done() or not started or not allowed(req):
            raise web.HTTPForbidden()
        ws=web.WebSocketResponse(compress=False,max_msg_size=44<<20)
        await ws.prepare(req)
        channel.set_result(ws)
        await asyncio.wait([done])
        return ws

    async def socket_handler(req):
        nonlocal started
        if started or not allowed(req):
            raise web.HTTPForbidden()
        started=True
        ws=web.WebSocketResponse(compress=False,max_msg_size=65536)
        await ws.prepare(req)
        try:
            with tempfile.TemporaryDirectory(dir=out) as work:
                prepare(Path(work))
                await session(ws,Path(work),out,api,channels)
            done.set_result(0)
        except Exception as e:
            done.set_exception(e)
        return ws

    app=web.Application(client_max_size=3<<20)
    app.router.add_get('/play',socket_handler)
    for path in channels:
        app.router.add_get(path,auxiliary)
    app.router.add_post('/shot/{frame}',shot)
    app.router.add_get('/{asset:.*}',page)
    runner=web.AppRunner(app,access_log=None)
    await runner.setup()
    await web.TCPSite(runner,'127.0.0.1',port).start()
    address=f'127.0.0.1:{runner.addresses[0][1]}'
    origin='http://'+address
    url=origin+'/#'+token
    print('[browser]',url,'logs',out,flush=True)
    chrome=None
    try:
        profile_dir = (contextlib.nullcontext(test_profile) if test_profile else
                       tempfile.TemporaryDirectory(dir=out))
        with profile_dir as profile:
            if os.getenv('DSF_CHROME'):
                chrome=subprocess.Popen(['google-chrome','--user-data-dir='+str(profile),'--no-first-run',
                    '--disable-background-networking','--no-default-browser-check','--use-angle=gl',
                    '--headless=new','--autoplay-policy=no-user-gesture-required',url])
            try:
                return await done
            finally:
                api.stop(chrome)
    finally:
        await runner.cleanup()
