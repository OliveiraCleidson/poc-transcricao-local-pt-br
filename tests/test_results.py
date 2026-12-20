from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from results import normalize, words


class ResultsTests(unittest.TestCase):
    def test_long_audio_vad_offsets(self):
        raw = [dict(text='Olá', tokens=[' O', 'lá'], start=42.5, end=43.5,
                    timestamps=[0., 0.16], end_timestamps=[0.16, 0.4])]
        self.assertEqual(normalize('tagarela-v2', raw, 50000), [
            dict(start=42500, end=42900, level='palavra', text='Olá')])

    def test_zero_width_not_interpolated(self):
        seq = [(' Uma', 2, 2), (' vez', 2, 90), (' só', 90, 90)]
        self.assertEqual(words(seq, 'Uma vez só'),
                         [dict(text='Uma vez só', start=2, end=90, level='grupo')])

    def test_no_invented_timestamps(self):
        self.assertEqual(words([], 'fala', (10, 50))[0]['level'], 'segmento')
        with self.assertRaises(ValueError):
            words([], 'fala')

    def test_whisper_whole_segment_with_no_duration(self):
        def segment(a, b, text):
            return dict(text=text, offsets={'from': a, 'to': b}, tokens=[])
        raw = dict(transcription=[segment(0, 50, 'um'), segment(50, 50, 'dois'),
                                  segment(60, 90, 'três'), segment(90, 90, 'quatro')])
        self.assertEqual(normalize('whisper-turbo', raw, 100), [
            dict(text='um', start=0, end=50, level='segmento'),
            dict(text='dois três quatro', start=50, end=90, level='grupo')])
        with self.assertRaises(ValueError):
            normalize('whisper-turbo', dict(transcription=[segment(50, 50, 'só')]), 100)
