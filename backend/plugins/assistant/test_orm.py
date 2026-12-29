import json

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import BusinessTable, BusinessTableRow, Project
from .services.assistant_tools import AssistantToolExecutor


class AssistantCatalogQueryTests(TestCase):
    def test_summary_does_not_read_record_statistics(self):
        user = get_user_model().objects.create_superuser('assistant-query')
        project = Project.objects.create(project_name='Assistant query')
        table = BusinessTable.objects.create(project=project, name='Visible', fields=[])
        executor = AssistantToolExecutor(None, project, user)
        with CaptureQueriesContext(connection) as captured:
            payload = json.loads(executor.execute('get_business_tables', '{}').content)
        self.assertEqual(payload['tables'], [{'id': table.pk, 'name': table.name, 'revision': table.revision}])
        record_queries = [query for query in captured.captured_queries
                          if BusinessTableRow._meta.db_table in query['sql']]
        self.assertEqual(record_queries, [])
