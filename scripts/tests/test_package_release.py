import importlib.util
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
import zipfile

spec = importlib.util.spec_from_file_location('package_release', Path(__file__).parents[1] / 'package_release.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReleasePackageTests(unittest.TestCase):
    def test_local_state_and_credentials_are_excluded_but_examples_remain(self):
        for name in ('.env', '.env.docker', 'backend/.env', 'backend/.plugin-state.json',
                     'backend/private_media/a.txt', 'frontend/node_modules/a.js',
                     'frontend/dist/index.html', 'releases/previous.zip', '.dev-logs/result.log',
                     'db.sql', 'private.key', '../outside.txt'):
            with self.subTest(name=name):self.assertFalse(module.deploy_path(name))
        for name in ('.env.docker.example', 'backend/.env.example', 'backend/initial_data/v1.json'):
            self.assertTrue(module.deploy_path(name))

    def test_archives_use_the_commit_and_preserve_existing_release_directories(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            for name in module.REQUIRED:
                target = root / name;target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'committed\n')
            subprocess.run(['git', 'add', '.'], cwd=root, check=True)
            subprocess.run(['git', '-c', 'user.name=Package test', '-c', 'user.email=test@example.invalid',
                            'commit', '-qm', 'test'], cwd=root, check=True)
            (root / 'DEPLOY.md').write_text('uncommitted edit', encoding='utf-8')
            (root / '.env.docker').write_text('local credentials', encoding='utf-8')
            output = module.package(root, output=root / 'release')
            with zipfile.ZipFile(next(output.glob('*.zip'))) as archive:
                self.assertEqual(archive.read('CMS/DEPLOY.md'), b'committed\n')
                self.assertNotIn('CMS/.env.docker', archive.namelist())
                manifest = json.loads(archive.read('CMS/RELEASE.json'))
                self.assertEqual(manifest['files']['DEPLOY.md']['sha256'], module.digest(b'committed\n'))
            self.assertEqual(len((output / 'SHA256SUMS.txt').read_text().splitlines()), 2)
            with self.assertRaises(FileExistsError):module.package(root, output=output)
