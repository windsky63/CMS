import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location('docker_env', Path(__file__).parents[1] / 'create_docker_env.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DockerEnvironmentTests(unittest.TestCase):
    def test_unique_credentials_and_existing_file_protection(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'environment'
            module.create(target)
            original = target.read_text()
            values = dict(line.split('=', 1) for line in original.splitlines() if line and not line.startswith('#'))
            passwords = [values[key] for key in ('DJANGO_SECRET_KEY', 'MYSQL_PASSWORD', 'MYSQL_ROOT_PASSWORD', 'ERP_ADMIN_PASSWORD')]
            self.assertEqual(len(set(passwords)), 4)
            self.assertTrue(all(len(value) >= 64 for value in passwords))
            with self.assertRaises(FileExistsError):
                module.create(target)
            self.assertEqual(target.read_text(), original)
