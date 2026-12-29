"""MySQL query regressions for integration credential reads."""
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext

from . import services, views
from .models import APIKey, APIKeyGrant
from .tests import fixtures
from pipecloud.models import Project


class OpenAPIQueryTests(TestCase):
    def setUp(self):
        fixtures(self)
        self.keys = [services.issue(self.admin, {
            'name': f'Partner {index}', 'actor': self.actor, 'kind': 'permanent',
            'scopes': list(services.SCOPES),
        }, [(self.project.pk, self.table.pk), (self.project.pk, self.hidden.pk)])[0]
            for index in range(3)]

    def test_management_list_batches_grants_and_related_names(self):
        request = RequestFactory().get('/keys/')
        request.user = self.admin
        with self.assertNumQueries(2):
            response = views.keys(request)
        self.assertEqual(response.status_code, 200)
        import json
        payload = json.loads(response.content)
        self.assertEqual(len(payload['keys']), 3)
        self.assertTrue(all(len(key['grants']) == 2 for key in payload['keys']))
        self.assertEqual(payload['keys'][0]['grants'][0]['project_name'], self.project.project_name)

    def test_applications_checks_loaded_grants_without_refetching_them(self):
        key = APIKey.objects.select_related('actor').get(pk=self.keys[0].pk)
        with CaptureQueriesContext(connection) as captured:
            payload = services.applications(key)
        grant_queries = [query for query in captured.captured_queries
                         if APIKeyGrant._meta.db_table in query['sql']]
        self.assertEqual(len(grant_queries), 1)
        self.assertEqual(payload['applications'], [{'id': self.project.pk, 'name': self.project.project_name}])

    def test_creation_loads_each_application_once_for_multiple_form_grants(self):
        body = {'name': 'Two forms', 'actor_id': self.actor.pk, 'kind': 'permanent',
                'scopes': list(services.SCOPES), 'grants': [
                    {'project_id': self.project.pk, 'table_id': table.pk}
                    for table in [self.table, self.hidden]]}
        with CaptureQueriesContext(connection) as captured:
            key, _ = services.create_key(self.admin, body)
        project_queries = [query for query in captured.captured_queries
                           if query['sql'].split(' FROM ', 1)[-1].startswith(f'`{Project._meta.db_table}` ')]
        self.assertEqual(len(project_queries), 1)
        self.assertEqual(key.grants.count(), 2)

    def test_rotation_reuses_grant_application_objects(self):
        key = self.keys[0]
        with CaptureQueriesContext(connection) as captured:
            new, _ = services.rotate_key(self.admin, key.pk, {'revision': key.revision})
        project_queries = [query for query in captured.captured_queries
                           if query['sql'].split(' FROM ', 1)[-1].startswith(f'`{Project._meta.db_table}` ')]
        self.assertEqual(project_queries, [])
        self.assertEqual(new.grants.count(), 2)
        key.refresh_from_db()
        self.assertEqual(key.status, 'revoked')
