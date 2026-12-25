from io import BytesIO
from tempfile import TemporaryDirectory
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase,override_settings
from django.utils import timezone
from django.core.exceptions import PermissionDenied,ValidationError
from pipecloud.models import Project
from .context import Context
from .models import FileUploadSession,StoredFile,FileVersion
from . import resumable_uploads as uploads,files


class ResumableUploadTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        override=override_settings(PRIVATE_MEDIA_ROOT=self.directory.name);override.enable();self.addCleanup(override.disable)
        self.user=get_user_model().objects.create_superuser('resume-admin')
        self.app=Project.objects.create(project_name='Resume');self.ctx=Context(self.user,self.app)
        self.client.force_login(self.user)
    def begin(self):return uploads.begin(self.ctx,{'name':'test.txt','size':6,'fingerprint':'same'})
    def test_pause_resume_duplicate_chunks_and_idempotent_completion(self):
        item=self.begin();uploads.append(self.ctx,item['id'],0,BytesIO(b'abc'))
        resumed=self.begin();self.assertEqual(resumed['id'],item['id']);self.assertEqual(resumed['offset'],3)
        self.assertEqual(uploads.append(self.ctx,item['id'],0,BytesIO(b'abc'))['offset'],3)
        with self.assertRaises(ValidationError):uploads.append(self.ctx,item['id'],0,BytesIO(b'bad'))
        with self.assertRaises(ValidationError):uploads.complete(self.ctx,item['id'])
        uploads.append(self.ctx,item['id'],3,BytesIO(b'def'))
        first=uploads.complete(self.ctx,item['id']);self.assertEqual(uploads.complete(self.ctx,item['id']),first)
        self.assertEqual(StoredFile.objects.count(),1);self.assertEqual(FileVersion.objects.count(),1)
        _,stream=files.download(self.ctx,first['file']['id']);self.assertEqual(stream.read(),b'abcdef');stream.close()
    def test_http_scope_and_raw_chunk_protocol(self):
        root=f'/api/pipecloud/platform/files/uploads/'
        response=self.client.post(root+f'?project_id={self.app.pk}',{'name':'test.txt','size':3,'fingerprint':'raw'},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content);identifier=response.json()['id']
        response=self.client.patch(root+f'{identifier}/?project_id={self.app.pk}',b'abc',content_type='application/octet-stream',headers={'Upload-Offset':'0'})
        self.assertEqual(response.status_code,200,response.content)
        other=Project.objects.create(project_name='Other')
        self.assertEqual(self.client.get(root+f'{identifier}/?project_id={other.pk}').status_code,404)
        self.assertEqual(self.client.post(root+f'{identifier}/complete/?project_id={self.app.pk}',{},content_type='application/json').status_code,200)
    def test_expired_sessions_are_cleaned_without_touching_live_uploads(self):
        item=self.begin();session=FileUploadSession.objects.get(pk=item['id']);part=uploads.path(session)
        FileUploadSession.objects.filter(pk=session.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(uploads.cleanup(),1);self.assertFalse(part.exists())

    def test_crash_residue_is_truncated_before_retry(self):
        item=self.begin();uploads.append(self.ctx,item['id'],0,BytesIO(b'abc'))
        with uploads.path(FileUploadSession.objects.get(pk=item['id'])).open('ab') as stream:stream.write(b'uncommitted')
        uploads.append(self.ctx,item['id'],3,BytesIO(b'def'))
        self.assertEqual(uploads.path(FileUploadSession.objects.get(pk=item['id'])).read_bytes(),b'abcdef')

    def test_revoked_permissions_and_changed_replacement_revision(self):
        item=self.begin()
        self.user.is_superuser=False;self.user.save()
        with self.assertRaises(PermissionDenied):uploads.append(self.ctx,item['id'],0,BytesIO(b'abc'))
        self.user.is_superuser=True;self.user.save()
        uploads.append(self.ctx,item['id'],0,BytesIO(b'abcdef'));result=uploads.complete(self.ctx,item['id'])['file']
        replacement=uploads.begin(self.ctx,{'name':'test.txt','size':6,'fingerprint':'replacement','target_id':result['id'],'revision':result['revision']})
        StoredFile.objects.filter(pk=result['id']).update(revision=result['revision']+1)
        with self.assertRaises(ValidationError):uploads.append(self.ctx,replacement['id'],0,BytesIO(b'abcdef'))
