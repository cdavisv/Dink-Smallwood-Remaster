"""python3 -m unittest discover -s tools/coord/tests

unreal_turn.sh v6 memory guard: a rendered (GPU) or exclusive step starts only with DINK_TURN_MIN_GB of MemAvailable and is
refused with exit 98 (and a Master log line) after DINK_TURN_MEM_WAIT seconds; a headless step is never held by it. The
script runs here with its own locks, queue and coordination folder, and a `ps` that lists no process, so it never waits for
(or touches) the machine's real Unreal queue.
"""
import os
import pathlib
import subprocess
import tempfile
import time
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / 'unreal_turn.sh'
NEVER = '100000'   # GB of MemAvailable no machine has


class MemWait(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        (t / 'bin').mkdir()
        (t / 'bin' / 'ps').write_text('#!/bin/sh\nexit 0\n')
        (t / 'bin' / 'ps').chmod(0o755)
        (t / 'coord').mkdir()
        self.log = t / 'coord' / 'COMMON_RULES.md'
        self.log.write_text('')
        self.env = dict(os.environ, PATH=f"{t / 'bin'}:{os.environ['PATH']}", DINK_COORD_DIR=str(t / 'coord'),
                        DINK_TURN_LOCK=str(t / 'l1'), DINK_TURN_LOCK2=str(t / 'l2'), DINK_TURN_GPULOCK=str(t / 'g'),
                        DINK_TURN_QUEUE=str(t / 'q'))
        for k in ('DINK_GPU', 'DINK_EXCLUSIVE', 'DINK_TURN_MIN_GB', 'DINK_TURN_MEM_WAIT', 'DISPLAY'):
            self.env.pop(k, None)

    def tearDown(self):
        self.tmp.cleanup()

    def turn(self, *cmd, **env):
        return subprocess.run(['bash', str(SCRIPT), *cmd], env=dict(self.env, **env), capture_output=True, text=True, timeout=120)

    def test_syntax(self):
        self.assertEqual(subprocess.run(['bash', '-n', str(SCRIPT)]).returncode, 0)

    def test_gpu_step_runs_with_memory(self):
        r = self.turn('echo', 'ran', DINK_GPU='1', DINK_TURN_MIN_GB='0')
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'ran'))
        self.assertEqual(self.log.read_text(), '')

    def test_gpu_step_refused_without_memory(self):
        r = self.turn('echo', 'ran', DINK_GPU='1', DINK_TURN_MIN_GB=NEVER, DINK_TURN_MEM_WAIT='0')
        self.assertEqual(r.returncode, 98)
        self.assertNotIn('ran', r.stdout)
        self.assertIn('memory guard', self.log.read_text())

    def test_exclusive_step_refused_without_memory(self):
        r = self.turn('echo', 'ran', DINK_EXCLUSIVE='1', DINK_TURN_MIN_GB=NEVER, DINK_TURN_MEM_WAIT='0')
        self.assertEqual(r.returncode, 98)
        self.assertNotIn('ran', r.stdout)

    def test_waits_before_refusing(self):
        t0 = time.monotonic()
        r = self.turn('echo', 'ran', DINK_GPU='1', DINK_TURN_MIN_GB=NEVER, DINK_TURN_MEM_WAIT='10')
        self.assertEqual(r.returncode, 98)
        self.assertGreaterEqual(time.monotonic() - t0, 10)
        self.assertIn('waiting for', r.stderr)

    def test_headless_step_not_held(self):
        r = self.turn('echo', 'ran', DINK_GPU='0', DINK_TURN_MIN_GB=NEVER, DINK_TURN_MEM_WAIT='0')
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'ran'))


if __name__ == '__main__':
    unittest.main()
