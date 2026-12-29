"""Verify a game-written checkpoint in two Chrome processes at the same origin."""
import asyncio
import hashlib
import os
from pathlib import Path
import runpy
import socket
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'native-port'))
import browser
import play


async def test():
    original = browser.prepare
    # Entering a fresh Free Drive progression triggers a game checkpoint.
    fixture = runpy.run_path(str(Path(__file__).with_name('free-drive.py')))
    launch_frames = browser.frames
    with tempfile.TemporaryDirectory(dir=ROOT/'.bench') as temp:
        profile = Path(temp)/'profile'
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        os.environ.update(DSF_WS_PORT=str(port), DSF_CHROME='1', DSF_SKIP_MOVIES='1',
                          DSF_TEST='1050 Return 8 1250 Return 8 1550 Return 8',
                          DSF_STOP='3150', DSF_MUTE='1')
        expected = None
        save = None

        def prepare(dest):
            nonlocal save
            if expected is None:
                fixture['prepare'](dest)
            else:
                original(dest)
            save = dest/browser.SAVE
            if expected is not None:
                save.unlink()

        async def verify(reader, ws, game, out, committed, settings):
            nonlocal expected
            if expected is not None:
                assert save.read_bytes() == expected, 'browser restored a different autosave'
            await launch_frames(reader, ws, game, out, committed, settings)
            if expected is None:
                assert '[profile] Browser committed autosave' in (out/'game.log').read_text(errors='replace')
                expected = save.read_bytes()
                assert len(expected) == browser.SIZE

        browser.prepare = prepare
        browser.frames = verify
        try:
            for iteration in (1, 2):
                os.environ['DSF_RUN'] = f'{Path(temp).name}/run{iteration}'
                await asyncio.wait_for(browser.launch(play, profile), timeout=130)
                os.environ['DSF_STOP'] = '120'
        finally:
            browser.prepare = original
            browser.frames = launch_frames
        print('Verified autosave across browser restarts', hashlib.sha256(expected).hexdigest())


if __name__ == '__main__':
    asyncio.run(test())
