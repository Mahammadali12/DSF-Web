#!/usr/bin/env python3
"""Launch the native game and SDL renderer, optionally playing Bink movies."""
from pathlib import Path
import os
import socket
import subprocess
import tempfile

root = Path(__file__).resolve().parent.parent
parent, child = socket.socketpair()
if os.getenv("DSF_MOVIES") == "1" and not os.getenv("DSF_SKIP_MOVIES"):
    parent.sendall(b"BIK1")
host, client = socket.socketpair()
host.sendall(b"DGL1")
renderer = subprocess.Popen(["native-port/renderer"], cwd=root, stdin=host)
host.close()
game = subprocess.Popen(['native-port/peloader'], cwd=root, stdin=child, stdout=client)
client.close()
child.close()
try:
    with parent, parent.makefile('rb') as stream:
        while header := stream.read(4):
            size = int.from_bytes(header, 'little')
            if len(header) != 4 or not 44 <= size <= 256 << 20:
                raise ValueError('Invalid movie size')
            with tempfile.TemporaryFile() as movie:
                while size:
                    data = stream.read(min(size, 1024*1024))
                    if not data:
                        raise EOFError('Incomplete movie')
                    movie.write(data)
                    size -= len(data)
                movie.seek(0)
                fd = movie.fileno()
                subprocess.run(['ffplay', '-loglevel', 'error', '-autoexit',
                                '-window_title', 'Driver San Francisco — Bink',
                                f'/proc/self/fd/{fd}'], pass_fds=(fd,), check=True)
            parent.sendall(b'1')
    result = game.wait()
finally:
    if game.poll() is None:
        game.terminate()
        game.wait()
    renderer.wait(timeout=5)
raise SystemExit(result)
