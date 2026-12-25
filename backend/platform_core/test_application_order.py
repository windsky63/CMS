from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase

from pipecloud.models import Project
from .applications import application_catalog, reorder_applications


class ApplicationOrderTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('order-admin', password='test')
        self.reader = get_user_model().objects.create_user('order-reader')
        self.apps = [Project.objects.create(project_name=name) for name in ('甲项目', '乙项目', '丙项目')]

    def test_admin_reorder_persists_and_rejects_stale_or_incomplete_lists(self):
        from django.core.exceptions import ValidationError
        before = [item.pk for item in self.apps]
        after = list(reversed(before))
        reorder_applications(self.admin, after, before)
        self.assertEqual([item['id'] for item in application_catalog(self.admin)], after)
        with self.assertRaises(ValidationError):
            reorder_applications(self.admin, before, before)
        with self.assertRaises(ValidationError):
            reorder_applications(self.admin, after[:-1], after)
        with self.assertRaises(ValidationError):
            reorder_applications(self.admin, [after[0]] * 3, after)
        self.assertEqual(list(Project.objects.values_list('pk', flat=True)), after)

    def test_non_admin_cannot_reorder(self):
        from django.core.exceptions import PermissionDenied
        ids = [item.pk for item in self.apps]
        with self.assertRaises(PermissionDenied):
            reorder_applications(self.reader, ids[::-1], ids)


class ApplicationOrderMigrationTests(TransactionTestCase):
    def test_existing_applications_upgrade_without_reordering_or_data_loss(self):
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        previous = [('pipecloud', '0007_project_icon_background')]
        latest = [('pipecloud', '0008_project_sort_order')]
        executor = MigrationExecutor(connection)
        restore = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate(previous)
            old = executor.loader.project_state(previous).apps.get_model('pipecloud', 'Project')
            first = old.objects.create(project_name='已有项目甲')
            second = old.objects.create(project_name='已有项目乙')
            MigrationExecutor(connection).migrate(latest)
            rows = list(Project.objects.values_list('id', 'project_name', 'sort_order'))
            self.assertEqual(rows, [(first.pk, '已有项目甲', 0), (second.pk, '已有项目乙', 0)])
            MigrationExecutor(connection).migrate(latest)
            self.assertEqual(Project.objects.count(), 2)
        finally:
            MigrationExecutor(connection).migrate(restore)
