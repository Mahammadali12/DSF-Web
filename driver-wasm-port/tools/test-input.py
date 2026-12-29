"""Run the real page handlers with synthetic DOM events in a private browser."""
import asyncio
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'native-port'))
import browser
import play

# Inject only into copies served by this test. Emit from the canvas and
# verify the raw packets passed to the game, including releases on blur.
INPUTS = """
worker.addEventListener('message', ({data:{testFrame:f}})=>{
  const key=(type,code)=>canvas.dispatchEvent(new KeyboardEvent(type,{code,bubbles:true}));
  if(f===100){
    for(const code of ['KeyW','KeyA','KeyS','KeyD'])key('keydown',code);
    const b=canvas.getBoundingClientRect();
    canvas.dispatchEvent(new MouseEvent('mousedown',{buttons:1,
      clientX:Math.round(b.left+b.width/2),clientY:Math.round(b.top+b.height/2)}));
  }
  if(f===115)window.dispatchEvent(new Event('blur'));
  for(const [start,code,length] of [[155,'ArrowLeft',8],[180,'ArrowRight',8],
    [205,'ShiftLeft',8],[850,'ArrowDown',10],[910,'ArrowUp',10],
    [1050,'Enter',8],[1250,'Enter',8],[1550,'Enter',8],
    [2540,'ShiftLeft',12],[2670,'ArrowUp',290],[2750,'ArrowLeft',14],[2830,'ArrowRight',14]]){
    if(f===start)key('keydown',code);
    if(f===start+length)key('keyup',code);
  }
});
"""

class Recorder:
    def __init__(self, writer):
        self.writer = writer
        self.seen = set()

    def write(self, packet):
        self.writer.write(packet)
        if len(packet) != browser.INPUT:
            return
        if packet[536] and all(packet[260+scan] for scan in (17,30,31,32)):
            x,y = struct.unpack_from('<ii',packet,516)
            assert abs(x-640)<=3 and abs(y-360)<=3, (x,y)
            self.seen.add('WASD and mouse')
        if 'WASD and mouse' in self.seen and not any(packet):
            self.seen.add('blur')
        for name,vk,scan in [('Down',40,208),('Up',38,200),('Left',37,203),
                             ('Right',39,205),('Shift',16,42),('Enter',13,28)]:
            if packet[4+vk]==scan and packet[260+scan]==128:
                self.seen.add(name)
            elif name in self.seen and not packet[260+scan]:
                self.seen.add(name+' released')

    async def drain(self):
        await self.writer.drain()


async def movie_probe(sock, channel):
    """Request a whole in-game cinematic on the movie socket during the menu."""
    loop = asyncio.get_running_loop()
    relay, client = socket.socketpair()
    client.setblocking(False)
    task = asyncio.create_task(original_movies(relay, channel))
    clip = (ROOT/'Common/fmv/cinematics/mis_ch7_dejavu_01.bik').read_bytes()
    count, = struct.unpack_from('<I',clip,8)
    width,height,hz,div = struct.unpack_from('<4I',clip,20)
    reader,writer = await asyncio.open_connection(sock=client)
    try:
        writer.write(struct.pack('<4I',1,1,len(clip),0)+clip)
        await writer.drain()
        start = loop.time()
        for frame in range(1,count+1):
            await asyncio.sleep(max(0,start+(frame-1)*div/hz-loop.time()))
            writer.write(struct.pack('<4I',2,1,frame,0))
            assert await reader.readexactly(4)==struct.pack('<I',1)
            await reader.readexactly(width*height*3//2)
        writer.write(struct.pack('<4I',3,1,0,0))
        await writer.drain()
        print('Browser cinematic frames',count,'size',width,height,flush=True)
        completed.set()
    finally:
        writer.close()
        await asyncio.gather(task,return_exceptions=True)
    await original_movies(sock,channel)


original_movies = browser.relay_movies
completed = asyncio.Event()


async def test():
    os.environ.update(DSF_WS_PORT='0',DSF_CHROME='1',DSF_SKIP_MOVIES='',DSF_SKIP_LOGOS='1',
                      DSF_MUTE='',DSF_CAPTURE_EVERY='50',DSF_STOP='1150',DSF_TEST='')
    browser.relay_movies = movie_probe
    original = browser.frames

    async def verify(reader, ws, game, *args):
        recorder = Recorder(game)
        await original(reader, ws, recorder, *args)
        print('Verified at game socket', sorted(recorder.seen))
        assert len(recorder.seen)==14
        assert completed.is_set()

    with tempfile.TemporaryDirectory(dir=ROOT/'.bench') as temp:
        page = Path(temp)/'index.html'
        worker = Path(temp)/'renderer-worker.mjs'
        page.write_text(browser.ASSETS['/'].read_text().replace('</script>',INPUTS+'</script>'))
        worker.write_text(browser.ASSETS['/renderer-worker.mjs'].read_text().replace(
            'last=frame;', 'last=frame;postMessage({testFrame:frame});'))
        browser.frames = verify
        browser.ASSETS.update({'/':page,'/renderer-worker.mjs':worker})
        await browser.launch(play)


if __name__=='__main__':
    asyncio.run(test())
