from copy import deepcopy

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import BusinessTable, BusinessTableRow, Project
from platform_core.context import Context
from platform_core.models import PluginConfiguration
from .services import boards


class DashboardQueryTests(TestCase):
    def test_identical_metrics_share_one_read_in_the_same_response(self):
        user = get_user_model().objects.create_superuser('dashboard-query')
        project = Project.objects.create(project_name='Dashboard query')
        table = BusinessTable.objects.create(project=project, name='Orders', fields=[])
        BusinessTableRow.objects.create(table=table, values={})
        widget = {'id': 'first', 'title': 'First', 'table_id': table.pk,
                  'query': {'metrics': [{'name': 'total', 'op': 'count'}]}}
        config = PluginConfiguration.objects.create(project=project, plugin_id='dashboard', values={'widgets': [widget]})
        ctx = Context(user, project)
        with CaptureQueriesContext(connection) as one:
            initial = boards.results(ctx)
        config.values = {'widgets': [widget, {**deepcopy(widget), 'id': 'second', 'title': 'Second'}]}
        config.save()
        with CaptureQueriesContext(connection) as two:
            result = boards.results(ctx)
        self.assertEqual(len(two), len(one))
        self.assertEqual(result['results'][0]['result'], initial['results'][0]['result'])
        self.assertEqual(result['results'][1]['result'], initial['results'][0]['result'])
        self.assertIsNot(result['results'][0]['result'], result['results'][1]['result'])
