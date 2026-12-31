#!/usr/bin/env python3
"""Run the native bridge and serve the game's Bink and PCM streams."""
import array
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parent.parent
PACKET = struct.Struct('<4I')


class Output:
    """Separate streams keep a cutscene from blocking Wwise's mixer thread."""
    def __init__(self, name, silent=False):
        self.name = name
        self.silent = silent or os.getenv('DSF_SILENT_OUTPUT') == '1'
        self.process = None
        self.disabled = bool(os.getenv("DSF_MUTE"))
        self.reported = False

    def write(self, data):
        if not data or self.disabled:
            return
        if not self.reported and any(data):
            peak = max(map(abs, array.array('h', data)))
            print(f'[sound] {self.name} 48 kHz stereo, first signal peak {peak}', file=sys.stderr)
            self.reported = True
        if not self.process:
            if shutil.which('paplay'):
                cmd = ['paplay', '--raw', '--rate=48000', '--channels=2', '--format=s16le',
                       '--latency-msec=65', '--stream-name=Driver SF ' + self.name]
                if self.silent:
                    cmd.append('--volume=0')
            elif self.silent:
                return
            elif shutil.which('aplay'):
                cmd = ['aplay', '-q', '-t', 'raw', '-f', 'S16_LE', '-c', '2', '-r', '48000']
            else:
                print('[sound] No paplay or aplay available', file=sys.stderr)
                self.disabled = True
                return
            self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            self.process.stdin.write(data)
            self.process.stdin.flush()
        except BrokenPipeError:
            self.disabled = True
            print('[sound] Playback device closed', file=sys.stderr)

    def close(self):
        if self.process:
            stop(self.process)
            self.process = None


def stop(proc):
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    if proc.stdout:
        proc.stdout.close()
    if proc.stdin:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass


def mixer(reader, silent=False):
    sink = Output('Wwise', silent)
    try:
        with reader:
            while data := reader.read(4096):
                sink.write(data)
    finally:
        sink.close()


class Movie:
    def __init__(self, stream, size):
        self.source = tempfile.TemporaryFile()
        while size:
            part = stream.read(min(size, 1 << 20))
            if not part:
                raise EOFError("Incomplete Bink stream")
            self.source.write(part)
            size -= len(part)
        self.source.seek(0)
        header = struct.unpack('<11I', self.source.read(44))
        self.w, self.h, self.rate, self.div, flags, tracks = header[5:]
        self.alpha = bool(flags & 0x100000)
        self.source.seek(44 + 8 * tracks)
        ids = struct.unpack(f'<{tracks}I', self.source.read(4 * tracks))
        # English dialogue is track 0. Effects/music are shared. Track 9 is Russian.
        self.audio = [i for i, track in enumerate(ids) if track in (0, 1, 2, 3, 4)]
        self.video = self.sound = None
        self.output = Output('Bink')
        self.next = 0

    def decoder(self, options):
        fd = self.source.fileno()
        cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-threads', '2',
               '-i', f'/proc/self/fd/{fd}', *options, '-']
        return subprocess.Popen(cmd, pass_fds=(fd,), stdout=subprocess.PIPE)

    def begin(self):
        stop(self.video)
        stop(self.sound)
        fmt = 'yuva420p' if self.alpha else 'yuv420p'
        self.video = self.decoder(['-an', '-pix_fmt', fmt, '-f', 'rawvideo'])
        if self.audio and not self.output.disabled:
            # The first track can be mono dialogue. Preserve stereo effects
            # by negotiating stereo for each input before mixing.
            inputs = ''.join(f'[0:a:{i}]aformat=channel_layouts=stereo[a{i}];'
                             for i in self.audio)
            sources = ''.join(f'[a{i}]' for i in self.audio)
            mix = (f'{inputs}{sources}amix=inputs={len(self.audio)}:normalize=0,'
                   'alimiter=limit=0.95')
            self.sound = self.decoder(['-vn', '-filter_complex', mix,
                                       '-ac', '2', '-ar', '48000', '-f', 's16le'])
        self.next = 1

    def frame(self, number, muted):
        if not self.next or number < self.next:
            self.begin()
        y = self.w * self.h
        c = ((self.w + 1)//2) * ((self.h + 1)//2)
        size = y + 2*c + (y if self.alpha else 0)
        while self.next <= number:
            pixels = self.video.stdout.read(size)
            if len(pixels) != size:
                return None
            if self.sound:
                end = self.next * 48000 * self.div // self.rate
                start = (self.next - 1) * 48000 * self.div // self.rate
                audio = self.sound.stdout.read((end-start)*4)
                if self.next == number and not muted:
                    self.output.write(audio)
            self.next += 1
        view = memoryview(pixels)
        planes = view[:y], view[y+c:y+2*c], view[y:y+c]
        return planes + (view[y+2*c:],) if self.alpha else planes

    def close(self):
        stop(self.video)
        stop(self.sound)
        self.output.close()
        self.source.close()


def serve(sock, audio=None):
    movies = {}
    try:
        with sock.makefile('rb') as stream:
            while data := stream.read(PACKET.size):
                op, ident, arg, muted = PACKET.unpack(data)
                if op == 1 and 44 <= arg <= 256 << 20:
                    movies[ident] = Movie(stream, arg)
                    if audio:
                        movies[ident].output.write = audio
                elif op == 2:
                    planes = movies[ident].frame(arg, muted)
                    sock.sendall(struct.pack('<I', int(bool(planes))))
                    for plane in planes or ():
                        sock.sendall(plane)
                elif op == 3:
                    movies.pop(ident).close()
                else:
                    raise ValueError('Invalid movie request')
    finally:
        for movie in movies.values():
            movie.close()


def backup_autosaves(root):
    """Preserve each distinct offline save before the game can replace it."""
    profiles = root / 'Ubisoft' / 'Driver San Francisco'
    for save in profiles.glob('*/savegames/autosave.dat'):
        data = save.read_bytes()
        directory = root / 'native-port' / 'profile-backups' / save.parents[1].name
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        dest = directory / (hashlib.sha256(data).hexdigest() + '.dat')
        if dest.exists() and dest.read_bytes() == data:
            continue
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as out:
            out.write(data)
        os.replace(out.name, dest)
        print(f'[profile] Saved a copy of {save} in {dest}', file=sys.stderr)


def lock_profiles(root):
    """Hold an advisory lock on this installation's offline profile directory."""
    path = root / 'Ubisoft' / 'Driver San Francisco'
    path.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(fd)
        raise
    return fd


def main():
    if os.getenv('DSF_WS_PORT'):
        import asyncio
        import browser
        return asyncio.run(browser.launch(sys.modules[__name__]))
    try:
        profile_fd = lock_profiles(ROOT)
    except BlockingIOError:
        print('[profile] Another session is using these saves. Close it before launching again.',
              file=sys.stderr)
        return 1
    try:
        return play(profile_fd)
    finally:
        os.close(profile_fd)


def play(profile_fd):
    backup_autosaves(ROOT)
    mode = 0 if os.getenv('DSF_SKIP_MOVIES') else 2 if os.getenv('DSF_SKIP_LOGOS') else 1
    if mode and not shutil.which('ffmpeg'):
        print('[bink] FFmpeg unavailable, skipping movies', file=sys.stderr)
        mode = 0
    r, w = os.pipe()
    os.set_blocking(w, False)
    worker = threading.Thread(target=mixer, args=(os.fdopen(r, 'rb'),), daemon=True)
    worker.start()
    renderer = game = None
    try:
        parent, child = socket.socketpair()
        host, client = socket.socketpair()
        with parent, child, host, client:
            parent.sendall(struct.pack('<4sII', b'BIK2', w, mode))
            host.sendall(b'DGL1')
            renderer = subprocess.Popen(['native-port/renderer'], cwd=ROOT, stdin=host)
            host.close()
            # Keep the lock through the loader's final save even if the parent exits.
            game = subprocess.Popen(['native-port/peloader'], cwd=ROOT, stdin=child,
                                    stdout=client, pass_fds=(w, profile_fd))
            child.close()
            client.close()
            os.close(w)
            w = None
            serve(parent)
            return game.wait()
    finally:
        if w is not None:
            os.close(w)
        stop(game)
        stop(renderer)
        worker.join(2)


if __name__ == '__main__':
    raise SystemExit(main())
