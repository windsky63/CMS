"""Real process regression for a supervisor killing the intermediate job process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


@unittest.skipUnless(os.name == 'nt', 'Windows process-handle regression')
class ParentGuardTests(unittest.TestCase):
    def test_parent_termination_stops_child_and_removes_private_scratch(self):
        from .process_guard import process_handle, wait_handle, close_handle
        with tempfile.TemporaryDirectory() as metadata:
            root = Path(tempfile.mkdtemp(prefix='erp-design-'))
            ready = Path(metadata)/'ready.json'
            code = '''import json,os,subprocess,sys,time
from pathlib import Path
root=Path(sys.argv[1]);ready=sys.argv[2]
config=root/'task.json'
config.write_text(json.dumps({'parent_pid':os.getpid(),'ready':ready}),encoding='utf-8')
subprocess.Popen([sys.executable,'-m','plugins.pcf_idf.test_process_guard',str(config)])
time.sleep(60)
'''
            parent = subprocess.Popen([sys.executable, '-c', code, str(root), str(ready)],
                                      cwd=Path(__file__).resolve().parents[2],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            handle = None
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertTrue(ready.exists(), 'worker did not start')
                handle = process_handle(json.loads(ready.read_text())['pid'])
                self.assertTrue(handle)
                parent.terminate()
                parent.wait(timeout=5)
                self.assertTrue(wait_handle(handle, 8000), 'calculation worker outlived its parent')
                deadline = time.monotonic() + 10
                while root.exists() and time.monotonic() < deadline:
                    time.sleep(.1)
                self.assertFalse(root.exists(), 'private input scratch was not reclaimed')
            finally:
                if parent.poll() is None:
                    parent.terminate()
                    parent.wait(timeout=5)
                if handle:
                    close_handle(handle)


if __name__ == '__main__':
    from plugins.pcf_idf.api import runner_main

    def probe(config):
        Path(config['ready']).write_text(json.dumps({'pid': os.getpid()}), encoding='utf-8')
        time.sleep(60)

    runner_main(probe)
