"""Test launcher backups and decode local samples without a sound device."""
import array
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from play import Movie, ROOT, backup_autosaves, lock_profiles, main


class ProfileTest(unittest.TestCase):
    def test_exclusive_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fd = lock_profiles(root)
            try:
                with patch('play.ROOT', root), patch('play.play') as run:
                    self.assertEqual(main(), 1)
                    run.assert_not_called()
                os.close(lock_profiles(root / 'independent'))
                with subprocess.Popen(['cat'], stdin=subprocess.PIPE, pass_fds=(fd,)) as child:
                    os.close(fd)
                    fd = None
                    with self.assertRaises(BlockingIOError):
                        lock_profiles(root)
                    child.communicate(timeout=5)
                os.close(lock_profiles(root))
            finally:
                if fd is not None:
                    os.close(fd)

    def test_preserve_distinct_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            save = root / 'Ubisoft/Driver San Francisco/player/savegames/autosave.dat'
            save.parent.mkdir(parents=True)
            backup_autosaves(root)
            self.assertFalse(save.exists())
            for data in (b'first', b'first', b'second'):
                save.write_bytes(data)
                backup_autosaves(root)
                self.assertEqual(save.read_bytes(), data)
            copies = root / 'native-port/profile-backups/player'
            self.assertCountEqual([p.read_bytes() for p in copies.iterdir()],
                                  [b'first', b'second'])


class MovieTest(unittest.TestCase):
    def open_clip(self, name):
        path = ROOT / 'Common' / 'fmv' / name
        with path.open('rb') as source, patch.dict(os.environ, DSF_MUTE=''):
            clip = Movie(source, path.stat().st_size)
        self.addCleanup(clip.close)
        return clip

    def test_dialogue_overlay(self):
        clip = self.open_clip('pips/uid06419_pip01.bik')
        clip.output.disabled = True
        y, cr, cb, alpha = clip.frame(9, False)
        self.assertEqual(len(y), clip.w * clip.h)
        self.assertEqual(len(cr), len(cb))
        self.assertEqual(len(cr), ((clip.w + 1)//2) * ((clip.h + 1)//2))
        self.assertEqual(len(alpha), len(y))
        self.assertEqual((min(alpha), max(alpha)), (0, 255))
        self.assertEqual(clip.frame(9, False)[0], y)

    def test_stereo_and_timing(self):
        clip = self.open_clip('cinematics/ch9_finale_01.bik')
        pcm = bytearray()
        clip.output.write = pcm.extend
        for i in range(1, 31):
            self.assertEqual(len(clip.frame(i, False)), 3)
        self.assertEqual(len(pcm), 4 * (30 * 48000 * clip.div // clip.rate))
        samples = array.array('h', pcm)
        self.assertNotEqual(samples[::2], samples[1::2])
        clip.frame(31, True)
        self.assertEqual(len(pcm), 2 * len(samples))


class CampaignMediaTest(unittest.TestCase):
    @unittest.skipUnless(os.getenv('DSF_TEST_ALL_MOVIES'), 'full Bink decode is opt-in')
    def test_decode_every_frame(self):
        """Check complete video and selected audio streams, independently of gameplay."""
        checked = frames = 0
        for folder in ('cinematics', 'pips'):
            files = sorted((ROOT / 'Common' / 'fmv' / folder).glob('*.bik'))
            self.assertTrue(files, f'No movies in {folder}')
            for path in files:
                with self.subTest(movie=path.name):
                    with path.open('rb') as source:
                        header = struct.unpack('<11I', source.read(44))
                        expected, tracks = header[2], header[10]
                        self.assertLessEqual(tracks, 32)
                        source.seek(44 + tracks * 8)
                        ids = struct.unpack(f'<{tracks}I', source.read(tracks * 4))
                    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '1',
                           '-i', str(path), '-map', '0:v:0']
                    for i, track in enumerate(ids):
                        if track in (0, 1, 2, 3, 4):
                            cmd.extend(['-map', f'0:a:{i}'])
                    cmd.extend(['-progress', 'pipe:1', '-nostats', '-f', 'null', '-'])
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    counts = [int(line[6:]) for line in result.stdout.splitlines()
                              if line.startswith('frame=')]
                    self.assertTrue(counts)
                    self.assertEqual(counts[-1], expected)
                    checked += 1
                    frames += expected
        print(f'Validated {checked} Bink files and {frames} video frames')


if __name__ == '__main__':
    unittest.main()
