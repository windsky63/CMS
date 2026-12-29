from django.contrib.auth import get_user_model
from django.test import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory

from pipecloud.models import Project
from platform_core.context import Context
from platform_core.models import FileVersion, StoredFile
from .workflow import authorize_inputs, materialize


class ParserInputQueryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser('parser-query')
        self.project = Project.objects.create(project_name='Parser query')
        self.ctx = Context(self.user, self.project)
        self.entries = []
        for index in range(4):
            item = StoredFile.objects.create(project=self.project, name=f'line-{index}.pcf')
            FileVersion.objects.create(file=item, number=1, storage_key=f'parser-query/{index}',
                                       size=3, sha256='0' * 64, name=item.name)
            self.entries.append({'id': item.pk, 'revision': 1, 'unit': 'Unit'})

    def test_authorize_inputs_batches_files_and_versions(self):
        with self.assertNumQueries(2):
            authorize_inputs(self.ctx, {'files': self.entries, 'options': {}})

    def test_missing_version_is_rejected(self):
        FileVersion.objects.filter(file_id=self.entries[-1]['id']).delete()
        with self.assertRaises(FileVersion.DoesNotExist):
            authorize_inputs(self.ctx, {'files': self.entries, 'options': {}})

    def test_materialize_reuses_download_file_metadata(self):
        with TemporaryDirectory() as directory, self.settings(PRIVATE_MEDIA_ROOT=directory):
            source = Path(directory) / 'parser-query' / '0'
            source.parent.mkdir()
            source.write_bytes(b'PCF')
            with self.assertNumQueries(2):
                output = materialize(self.ctx, self.entries[0], Path(directory) / 'inputs')
            self.assertEqual(output.read_bytes(), b'PCF')
            self.assertEqual(output.name, 'line-0.pcf')
