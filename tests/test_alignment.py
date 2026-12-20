import unittest

from scripts.alignment import align, markdown


def turn(start, end, speaker):
    return dict(start=start, end=end, speaker=speaker)


def unit(start, end, text='fala'):
    return dict(start=start, end=end, text=text)


class AlignmentTests(unittest.TestCase):
    def test_gap_change_and_tie(self):
        turns = [turn(100, 300, 'A'), turn(300, 800, 'B')]
        units = [unit(0, 100), unit(200, 400), unit(250, 450), unit(500, 800)]
        rows = align(units, turns, 800)
        self.assertEqual([r['speaker'] for r in rows], ['sem atribuição', 'ambíguo', 'B', 'B'])
        self.assertTrue(rows[2]['multiple'])
        self.assertEqual(markdown(rows).count('fala'), 4)

    def test_overlap_and_duplicate_turn(self):
        turns = [turn(0, 200, 'A'), turn(0, 200, 'A'), turn(100, 150, 'B')]
        row, = align([unit(0, 200)], turns, 200)
        self.assertEqual(row['coverage_ms'], {'A': 200, 'B': 50})
        self.assertEqual(row['speaker'], 'ambíguo')
        self.assertTrue(row['overlap'])

    def test_invalid_timing(self):
        for bad in [unit(-1, 5), unit(1, 1), unit(4, 6), {'text': 'sem tempo'}]:
            with self.assertRaises((ValueError, KeyError)):
                align([bad], [turn(0, 5, 'A')], 5)

    def test_anonymous_speakers_and_padded_end(self):
        from scripts.alignment import turns
        raw = [turn(1.5, 2.01, 'B'), turn(0.1, 0.9, 'B'), turn(0.8, 1.2, 'A')]
        rows = turns(raw, 2000)
        self.assertEqual([r['speaker'] for r in rows],
                         ['Participante 01', 'Participante 02', 'Participante 01'])
        self.assertEqual(rows[-1]['end'], 2000)
        self.assertLess(rows[1]['start'], rows[0]['end'])
