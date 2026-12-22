from django.contrib.auth import get_user_model
from django.test import TransactionTestCase

from pipecloud.models import AccessRole, BusinessTable, Project, UserProjectRole
from pipecloud.services import business_table_storage as storage
from .services.table_proposals import prepare


class ProposalTests(TransactionTestCase):
    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_confirm_is_bound_to_project_and_rechecks_both_permissions(self):
        user = get_user_model().objects.create_user('proposal_designer')
        role = AccessRole.objects.create(name='建表', permissions=['form.design', 'form.ai'])
        project = Project.objects.create(project_name='订单')
        other = Project.objects.create(project_name='进度')
        for app in (project, other):
            UserProjectRole.objects.create(user=user, project=app, role=role)
        self.client.force_login(user)
        draft = prepare(project, user, {
            'name': '客户',
            'fields': [{'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True}],
        })

        def confirm(app):
            return self.client.post(
                f'/api/pipecloud/business-tables/apply-proposal/?project_id={app.pk}',
                {'token': draft['token']}, content_type='application/json',
            )

        self.assertEqual(confirm(other).status_code, 400)
        for code in ('form.design', 'form.ai'):
            role.permissions = [code]
            role.save()
            self.assertEqual(confirm(project).status_code, 403)
        self.assertFalse(BusinessTable.objects.exists())
        role.permissions = ['form.design', 'form.ai']
        role.save()
        response = confirm(project)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(BusinessTable.objects.get().project_id, project.pk)
