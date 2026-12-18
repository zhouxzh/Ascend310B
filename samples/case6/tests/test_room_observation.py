"""Build and run the offline C++ test of the active frontier observation selector."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class RoomObservationCppTest(unittest.TestCase):
    def test_room_observation_cpp(self):
        compiler = shutil.which('g++')
        if not compiler:
            self.skipTest('g++ is not installed')
        source = Path(__file__).with_name('test_room_observation.cpp')
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / 'room_observation_test'
            subprocess.run(
                [compiler, '-std=c++17', '-Wall', '-Wextra', '-O2', str(source), '-o', str(binary)],
                check=True,
                cwd=source.parent,
            )
            subprocess.run([str(binary)], check=True, cwd=source.parent)
