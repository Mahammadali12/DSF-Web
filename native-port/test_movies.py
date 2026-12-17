"""Decode short samples from the local installation, without a sound device."""
import array
import os
import unittest
from unittest.mock import patch

from play import Movie, ROOT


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


if __name__ == '__main__':
    unittest.main()
