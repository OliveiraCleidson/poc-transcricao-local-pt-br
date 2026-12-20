from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import benchmark as bench


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []
        self.cases = {n: {} for n in bench.CASES}

    def invoke(self, fail=None, resume=False, environment=None):
        def fake(folder, step, case, ms, fd, stats):
            key = folder.name, step
            self.calls.append(key)
            if key == fail:
                raise OSError('simulated')
            stats.update(files={}, duration_ms=1000)
        with patch.object(bench, 'task', fake), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return bench.run(self.root, 't', resume, self.cases, environment or {}, 0)

    def report(self):
        return json.loads((self.root / 'resultados/t/execucao.json').read_text())

    def test_partial_and_resume(self):
        failed = 'reuniao-01', 'apple-pt-br'
        self.assertEqual(self.invoke(failed), 1)
        self.assertEqual(self.calls, [(name, step) for name in bench.CASES for step in bench.STEPS])
        self.assertEqual(self.report()['status'], 'parcial')
        self.calls.clear()
        self.assertEqual(self.invoke(resume=True), 0)
        self.assertEqual(self.calls, [failed])
        with self.assertRaisesRegex(ValueError, 'mudaram'):
            self.invoke(resume=True, environment={'new': True})
        with self.assertRaises(FileExistsError):
            self.invoke()

    def test_diarization_error_blocks_only_one_meeting(self):
        self.invoke(('reuniao-01', 'diarizacao'))
        self.assertEqual(len(self.calls), 8)
        report = self.report()['tasks']
        self.assertEqual(report['reuniao-01']['whisper-turbo']['status'], 'bloqueado')
        self.assertEqual(report['reuniao-02']['tagarela-v2']['status'], 'ok')

    def test_lock(self):
        with bench.exclusive(self.root):
            with self.assertRaises(RuntimeError), bench.exclusive(self.root):
                self.fail('segunda fila')

    def test_critical_pressure_stops_before_start(self):
        with patch.object(bench, 'pressure', return_value=4), self.assertRaises(bench.CriticalMemory):
            bench.worker([], 0, {}, self.root / 'unused')

    def test_invalid_label(self):
        with self.assertRaises(ValueError):
            bench.run(self.root, '../escape', False, {}, {}, 0)
