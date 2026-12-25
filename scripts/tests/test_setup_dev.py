import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import run_dev as dev, setup_dev as setup


@patch.object(setup.sys, 'platform', 'win32')
class FrontendDependencySetupTests(unittest.TestCase):
    def frontend(self, pid=101, root=None):
        root = root or dev.ROOT
        return {'ProcessId': pid, 'ParentProcessId': 1,
                'CommandLine': f'node "{root}/frontend/node_modules/.bin/../vite/bin/vite.js" --port 5174'}

    def test_reinstall_releases_only_this_projects_vite_before_npm_ci(self):
        events = []
        with tempfile.TemporaryDirectory() as directory:
            frontend = Path(directory)
            (frontend / 'package.json').write_text('{}')
            (frontend / 'package-lock.json').write_text('{}')
            (frontend / 'node_modules/.bin').mkdir(parents=True)
            (frontend / 'node_modules/.bin/vite.cmd').touch()
            inventory = [self.frontend(), self.frontend(202, Path('D:/other-project'))]
            with patch.object(setup, 'FRONTEND', frontend), patch.object(setup, 'STAMP', frontend / 'stamp.json'), \
                 patch.object(setup, 'check_python_packages'), patch.object(setup.shutil, 'which', side_effect=lambda name: name), \
                 patch.object(setup.subprocess, 'check_output', return_value='v22.12.0'), \
                 patch.object(setup, 'run', side_effect=lambda args, **kwargs: events.append(args)), \
                 patch.object(dev, 'process_inventory', return_value=inventory), \
                 patch.object(dev.subprocess, 'run', side_effect=lambda args, **kwargs: events.append(args)), \
                 patch.object(dev, 'wait_frontend_exit', side_effect=lambda pid: events.append(['wait-for-exit',pid])), \
                 patch('sys.stdout', new_callable=io.StringIO):
                setup.prepare()
                setup.prepare()  # A subsequent launch must reuse synchronized dependencies.
            kills = [args for args in events if args[0] == 'taskkill.exe']
            self.assertEqual(kills, [['taskkill.exe', '/PID', '101', '/T', '/F']])
            self.assertLess(events.index(kills[0]), events.index(['npm.cmd', 'ci']))
            self.assertLess(events.index(kills[0]),events.index(['wait-for-exit',101]))
            self.assertLess(events.index(['wait-for-exit',101]),events.index(['npm.cmd','ci']))
            self.assertEqual(events.count(['npm.cmd', 'ci']), 1)
            self.assertTrue(json.loads((frontend / 'stamp.json').read_text())['fingerprint'])

    def test_check_only_does_not_stop_frontend_or_install(self):
        with tempfile.TemporaryDirectory() as directory:
            frontend = Path(directory)
            (frontend / 'package.json').write_text('{}')
            (frontend / 'package-lock.json').write_text('{}')
            with patch.object(setup, 'FRONTEND', frontend), patch.object(setup, 'STAMP', frontend / 'stamp.json'), \
                 patch.object(setup, 'check_python_packages'), patch.object(setup.shutil, 'which', side_effect=lambda name: name), \
                 patch.object(setup.subprocess, 'check_output', return_value='v22.12.0'), \
                 patch.object(dev, 'process_inventory') as inventory, patch.object(setup, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'need synchronization'):
                    setup.prepare(check_only=True)
            inventory.assert_not_called()
            run.assert_not_called()


class FrontendProcessSafetyTests(unittest.TestCase):
    def relative_frontend(self, root=None):
        root=root or dev.ROOT
        return {'ProcessId':303,'ParentProcessId':1,
                'CommandLine':'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5174 --strictPort',
                'NativeModules':[str(root/'frontend/node_modules/@rolldown/binding-win32-x64-msvc/rolldown-binding.win32-x64-msvc.node')]}

    def test_relative_vite_requires_native_module_ownership(self):
        own=self.relative_frontend()
        self.assertTrue(dev.is_project_frontend(own))
        self.assertEqual(dev.existing('frontend',[own])['ProcessId'],303)
        self.assertFalse(dev.is_project_frontend(self.relative_frontend(Path('D:/other-project'))))
        self.assertFalse(dev.is_project_frontend({**own,'NativeModules':[]}))
        self.assertFalse(dev.is_project_frontend({**own,'CommandLine':'node node_modules/vite-other/bin/vite.js'}))

    def test_relative_project_vite_is_stopped_but_other_projects_are_kept(self):
        own=self.relative_frontend()
        foreign={**self.relative_frontend(Path('D:/other-project')),'ProcessId':404}
        with patch.object(dev,'process_inventory',return_value=[own,foreign]), \
             patch.object(dev.subprocess,'run') as stop,patch.object(dev,'wait_frontend_exit') as wait, \
             patch('sys.stdout',new_callable=io.StringIO):
            dev.stop_frontend_for_install()
        self.assertEqual(stop.call_args.args[0],['taskkill.exe','/PID','303','/T','/F'])
        self.assertEqual(stop.call_count,1)
        wait.assert_called_once_with(303)

    def test_inventory_probes_native_modules_only_for_relative_vite(self):
        own=self.relative_frontend()
        absolute=FrontendDependencySetupTests().frontend()
        values=[own,absolute,{'ProcessId':505,'ParentProcessId':1,'CommandLine':'node unrelated-tool.js'}]
        result=type('Result',(),{'stdout':json.dumps(values)})()
        with patch.object(dev.subprocess,'CREATE_NO_WINDOW',0,create=True), \
             patch.object(dev.subprocess,'run',return_value=result), \
             patch.object(dev,'native_modules',return_value=own['NativeModules']) as probe:
            inventory=dev.process_inventory()
        probe.assert_called_once_with(303)
        self.assertEqual(inventory[0]['NativeModules'],own['NativeModules'])

    def test_changed_pid_is_not_stopped(self):
        original = FrontendDependencySetupTests().frontend()
        changed = {**original, 'CommandLine': 'node other-project/vite/bin/vite.js'}
        with patch.object(dev, 'process_inventory', side_effect=[[original], [changed]]), \
             patch.object(dev.subprocess, 'run') as stop:
            with self.assertRaisesRegex(RuntimeError, 'changed'):
                dev.stop_frontend_for_install()
        stop.assert_not_called()

    def test_stop_failure_aborts_dependency_installation(self):
        original = FrontendDependencySetupTests().frontend()
        with patch.object(dev, 'process_inventory', return_value=[original]), \
             patch.object(dev.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, ['taskkill.exe'])), \
             patch('sys.stdout', new_callable=io.StringIO):
            with self.assertRaises(subprocess.CalledProcessError):
                dev.stop_frontend_for_install()


if __name__ == '__main__':
    unittest.main()
