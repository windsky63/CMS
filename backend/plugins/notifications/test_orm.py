from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import AccessRole, Project, UserProjectRole
from .inbox import mark
from .models import Notification


class NotificationQueryTests(TestCase):
    def test_mark_reuses_authorization_for_the_same_resource(self):
        user = get_user_model().objects.create_user('message-query')
        project = Project.objects.create(project_name='Messages')
        role = AccessRole.objects.create(name='Message query', permissions=['project.view'])
        UserProjectRole.objects.create(user=user, project=project, role=role)
        items = [Notification.objects.create(user=user, project=project, key=f'message.{index}',
                 title='Message', resource={'type': 'application'}) for index in range(3)]
        with CaptureQueriesContext(connection) as one:
            mark(user, {'ids': [items[0].pk]})
        with CaptureQueriesContext(connection) as many:
            mark(user, {'ids': [item.pk for item in items]})
        self.assertEqual(len(many), len(one))
        self.assertEqual(Notification.objects.filter(read=True).count(), 3)
