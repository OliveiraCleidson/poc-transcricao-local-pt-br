import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import media


class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for name in media.CASES:
            folder = self.base / 'entradas' / name
            folder.mkdir(parents=True)
            (folder / 'referencia.vtt').write_text('WEBVTT\n')
            with wave.open(str(folder / 'audio.wav'), 'wb') as out:
                out.setparams((2, 2, 48000, 0, 'NONE', ''))
                out.writeframes(bytes(48000 * 4))
        self.folder = folder

    def test_normalize_two_cases(self):
        before = media.inputs(self.base)
        for name, case in before.items():
            dest = self.base / (name + '.wav')
            subprocess.run(media.OFFLINE + media.decode_command(case, dest), check=True)
            self.assertEqual(media.duration(dest, case), 1000)
        self.assertEqual(before, media.inputs(self.base))

    def test_missing_or_ambiguous(self):
        (self.folder / 'audio.mp3').write_bytes(b'extra')
        with self.assertRaises(ValueError):
            media.inputs(self.base)
        (self.folder / 'audio.mp3').unlink()
        (self.folder / 'referencia.vtt').unlink()
        with self.assertRaises(ValueError):
            media.inputs(self.base)

    def test_explicit_track(self):
        audio = self.folder / 'audio.wav'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', audio, '-map', '0:a', '-map',
                        '0:a', self.folder / 'audio.mka'], check=True)
        audio.unlink()
        with self.assertRaisesRegex(ValueError, 'trilha.txt'):
            media.inspect_case(self.folder)
        (self.folder / 'trilha.txt').write_text('1')
        self.assertEqual(media.inspect_case(self.folder)['track'], 1)
