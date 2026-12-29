"""Run a private Free Drive benchmark with the local game's progression selection.

As in the project's chapter-start tests, select Free Drive (progression 22)
in a temporary copy. Never install the fixture or write a native save back.
"""
import asyncio
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'native-port'))
import browser
import play

original = browser.prepare
stream = browser.frames


async def frames(reader, ws, game, out, committed, settings):
    """Back away from a collision if the captured map has stopped moving."""
    helper = Path(__file__).with_name('recover-drive.py')
    with (out/'motion.log').open('w') as log:
        monitor = subprocess.Popen([sys.executable, helper, out], stdout=log)
        try:
            await stream(reader, ws, game, out, committed, settings)
        finally:
            play.stop(monitor)


def prepare(dest):
    original(dest)
    media = dest/'media'
    scripts = 'ScriptsLuaScripts.fchunk'
    data = bytearray((ROOT/'media'/scripts).read_bytes())
    if hashlib.sha256(data).hexdigest() != '17fb9c7208f0b936d3977b04077f7cc49243b14fd3a0112d58f465c7984aa8c0':
        raise ValueError('Unknown script version for Free Drive fixture')
    if not media.is_symlink() or media.resolve() != ROOT/'media':
        raise ValueError('Expected a private test directory')
    media.unlink()
    media.mkdir()
    for source in (ROOT/'media').iterdir():
        if source.name != scripts:
            (media/source.name).symlink_to(source)
    # The launcher's Lua function normally reads GetProgression() into R0.
    # Use its own constants 4 * 6 - 2 - 0 for this isolated test session.
    struct.pack_into('<3I', data, 0x13b3d4, 14+(0x111<<23)+(0x172<<14),
                     13+(0x12d<<14), 13+(0x104<<14))
    (media/scripts).write_bytes(data)


if __name__ == '__main__':
    browser.prepare = prepare
    browser.frames = frames
    os.environ.update(DSF_CHROME='1', DSF_WS_PORT='0', DSF_SKIP_MOVIES='1', DSF_TEST_SHIFT='1')
    os.environ.setdefault('DSF_MUTE','1')
    os.environ.setdefault('DSF_CAPTURE_EVERY','200')
    os.environ.setdefault('DSF_BEGIN','3800')
    os.environ.setdefault('DSF_TEST','1050 Return 8 1250 Return 8 1550 Return 8 '
                          '2650 Return 12 2770 Return 12 2890 Return 12')
    raise SystemExit(asyncio.run(browser.launch(play)))
