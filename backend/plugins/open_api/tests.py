from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from pipecloud.models import AccessRole, BusinessTable, BusinessTableRow, OperationLog, Project, UserProjectRole
from platform_core.models import FormShare, PluginApplication, RoleApplicationAccess, RoleScopePolicy
from . import services
from .models import APIAudit, APIKey, APIKeyGrant
from .schema import BASE_PATH, document


MANAGEMENT = '/api/pipecloud/open-api'
FIELDS = [{'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': False},
          {'key': 'quantity', 'label': '数量', 'type': 'integer', 'required': False, 'unique': False}]


def fixtures(case):
    case.admin = get_user_model().objects.create_superuser('open-admin')
    case.actor = get_user_model().objects.create_user('integration')
    case.project = Project.objects.create(project_name='Authorized application')
    case.other = Project.objects.create(project_name='Other application')
    case.table = BusinessTable.objects.create(project=case.project, name='Authorized table', fields=FIELDS)
    case.hidden = BusinessTable.objects.create(project=case.project, name='Hidden table', fields=FIELDS)
    case.role = AccessRole.objects.create(name='Integration reader', permissions=['project.view', 'form.view'])
    UserProjectRole.objects.create(user=case.actor, project=case.project, role=case.role)
    BusinessTableRow.objects.bulk_create([BusinessTableRow(table=case.table, values={'code': f'P-{i}', 'quantity': i}) for i in range(1, 4)])
    case.manager = Client()
    case.manager.force_login(case.admin)
    case.external = Client(enforce_csrf_checks=True)


class OpenAPITests(TestCase):
    def setUp(self):
        fixtures(self)

    def config(self, **overrides):
        return {'name': 'Partner', 'actor_id': self.actor.pk, 'kind': 'permanent',
                'scopes': list(services.SCOPES), 'grants': [{'project_id': self.project.pk, 'table_id': self.table.pk}], **overrides}

    def issue(self, **overrides):
        response = self.manager.post(f'{MANAGEMENT}/keys/', self.config(**overrides), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()
        return APIKey.objects.get(pk=result['key']['id']), {'HTTP_AUTHORIZATION': f"Bearer {result['secret']}"}

    def query_path(self, project=None, table=None):
        return f'{BASE_PATH}/applications/{project or self.project.pk}/tables/{table or self.table.pk}/query/'

    def test_permanent_key_reads_without_session_or_csrf_and_is_never_returned_again(self):
        key, headers = self.issue()
        response = self.external.post(self.query_path(), {'page_size': 2}, content_type='application/json', **headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['total'], 3)
        self.assertEqual(len(response.json()['rows']), 2)
        self.assertEqual(set(response.json()['table']), {'id', 'name', 'revision', 'fields'})
        self.assertEqual(set(response.json()['rows'][0]), {'id', 'values', 'revision', 'state'})
        self.assertNotIn('sessionid', self.external.cookies)
        self.assertIsNone(key.expires_at)
        self.assertNotIn(headers['HTTP_AUTHORIZATION'].split(' ')[1], key.digest)
        listed = self.manager.get(f'{MANAGEMENT}/keys/')
        self.assertNotIn(b'"secret"', listed.content)
        self.assertNotIn(key.digest.encode(), listed.content)
        self.assertEqual(listed['Cache-Control'], 'private, no-store')
        audit = APIAudit.objects.filter(event='external_query').get()
        self.assertEqual(audit.actor, self.actor)
        self.assertEqual(str(audit.request_id), response['X-Request-ID'])
        self.assertNotIn('P-1', str(audit.__dict__))
        self.assertFalse(OperationLog.objects.filter(path=self.query_path()).exists())

    def test_temporary_key_expires_at_exact_boundary_and_permanent_does_not(self):
        expires = timezone.now() + timedelta(hours=1)
        key, headers = self.issue(kind='temporary', expires_at=expires.isoformat())
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 200)
        with patch('plugins.open_api.services.timezone.now', return_value=expires):
            response = self.external.get(f'{BASE_PATH}/applications/', **headers)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response['WWW-Authenticate'], 'Bearer')
        self.assertEqual(response.json()['code'], 'invalid_key')
        permanent, headers = self.issue()
        with patch('plugins.open_api.services.timezone.now', return_value=expires + timedelta(days=100)):
            self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 200)

    def test_creation_validates_type_expiration_scope_actor_and_grants(self):
        cases = [dict(kind='unknown'), dict(kind='temporary'), dict(kind='temporary', expires_at='2020-01-01T00:00:00Z'),
                 dict(kind='temporary', expires_at='2099-01-01T00:00:00'), dict(expires_at='2099-01-01T00:00:00Z'),
                 dict(scopes=[]), dict(scopes=['records.write']), dict(rate_limit=0), dict(rate_limit=True),
                 dict(grants=[]), dict(name=''), dict(actor_id=self.admin.pk),
                 dict(grants=[{'project_id': self.other.pk, 'table_id': self.table.pk}])]
        for values in cases:
            with self.subTest(values=values):
                response = self.manager.post(f'{MANAGEMENT}/keys/', self.config(**values), content_type='application/json')
                self.assertIn(response.status_code, (400, 403, 404), response.content)
        self.assertEqual(APIKey.objects.count(), 0)

    def test_database_enforces_kind_and_expiry(self):
        key, _ = self.issue()
        with self.assertRaises(IntegrityError), transaction.atomic():
            APIKey.objects.filter(pk=key.pk).update(kind='temporary')

    def test_admin_cookie_never_substitutes_for_key_and_query_string_key_is_rejected(self):
        self.external.force_login(self.admin)
        for headers in ({}, {'HTTP_AUTHORIZATION': 'Bearer wrong'}, {'HTTP_X_API_KEY': 'wrong'}):
            response = self.external.get(f'{BASE_PATH}/applications/', **headers)
            self.assertEqual(response.status_code, 401)
        key, headers = self.issue()
        response = self.external.get(f'{BASE_PATH}/applications/?api_key=not-a-real-key', **headers)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('api_key', APIAudit.objects.first().path)

    def test_key_cannot_authenticate_internal_or_management_routes(self):
        _, headers = self.issue()
        for path in ('/api/pipecloud/projects/', f'{MANAGEMENT}/keys/', '/api/pipecloud/accounts/users/'):
            self.assertEqual(self.external.get(path, **headers).status_code, 401)
        self.external.force_login(self.actor)
        self.assertEqual(self.external.get(f'{MANAGEMENT}/keys/', **headers).status_code, 403)
        csrf_manager = Client(enforce_csrf_checks=True)
        csrf_manager.force_login(self.admin)
        response = csrf_manager.post(f'{MANAGEMENT}/keys/', self.config(), content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_only_explicit_grants_are_listed_and_cross_application_is_hidden(self):
        _, headers = self.issue()
        listed = self.external.get(f'{BASE_PATH}/applications/', **headers).json()['applications']
        self.assertEqual([item['id'] for item in listed], [self.project.pk])
        listed = self.external.get(f'{BASE_PATH}/applications/{self.project.pk}/tables/', **headers).json()['tables']
        self.assertEqual([item['id'] for item in listed], [self.table.pk])
        for path in (self.query_path(table=self.hidden.pk), self.query_path(project=self.other.pk)):
            self.assertEqual(self.external.post(path, {}, content_type='application/json', **headers).status_code, 404)
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/{self.other.pk}/tables/', **headers).status_code, 404)

    def test_scopes_are_independent_from_underlying_roles(self):
        _, headers = self.issue(scopes=['tables.read'])
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 403)
        self.assertEqual(self.external.post(self.query_path(), {}, content_type='application/json', **headers).status_code, 403)
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/{self.project.pk}/tables/{self.table.pk}/', **headers).status_code, 200)
        self.role.permissions = ['project.view']; self.role.save()
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/{self.project.pk}/tables/{self.table.pk}/', **headers).status_code, 404)

    def test_form_scope_revocation_takes_effect_without_reissuing_key(self):
        _, headers = self.issue()
        RoleScopePolicy.objects.create(role=self.role)
        RoleApplicationAccess.objects.create(role=self.role, project=self.project, all_forms=False, tables=[self.hidden.pk])
        self.assertEqual(self.external.post(self.query_path(), {}, content_type='application/json', **headers).status_code, 404)

    def test_disabled_application_is_not_visible_through_existing_grants(self):
        _, headers = self.issue()
        PluginApplication.objects.create(project=self.project, plugin_id='no_longer_installed')
        response = self.external.get(f'{BASE_PATH}/applications/', **headers)
        self.assertEqual(response.json()['applications'], [])
        self.assertEqual(self.external.post(self.query_path(), {}, content_type='application/json', **headers).status_code, 404)

    def test_actor_disabled_deleted_or_promoted_to_admin_rejects_key(self):
        _, headers = self.issue()
        self.actor.is_active = False; self.actor.save()
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 401)
        self.actor.is_active = True; self.actor.is_superuser = True; self.actor.save()
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 401)
        self.actor.delete()
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 401)

    def test_shared_form_requires_both_explicit_grant_and_current_share(self):
        shared = BusinessTable.objects.create(project=self.other, name='Shared', fields=FIELDS)
        FormShare.objects.create(table=shared, project=self.project, mode='read', actor=self.admin)
        _, headers = self.issue(grants=[{'project_id': self.project.pk, 'table_id': shared.pk}])
        path = self.query_path(table=shared.pk)
        self.assertEqual(self.external.post(path, {}, content_type='application/json', **headers).status_code, 200)
        FormShare.objects.filter(table=shared, project=self.project).update(mode='none')
        self.assertEqual(self.external.post(path, {}, content_type='application/json', **headers).status_code, 404)

    def test_filters_sort_projection_and_cursor_keep_public_contract(self):
        _, headers = self.issue()
        response = self.external.post(self.query_path(), {'filter': {'field': 'quantity', 'op': 'gte', 'value': 2},
            'fields': ['code'], 'sort': [{'field': 'quantity', 'direction': 'desc'}]}, content_type='application/json', **headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row['values'] for row in response.json()['rows']], [{'code': 'P-3'}, {'code': 'P-2'}])
        first = self.external.post(self.query_path(), {'cursor': 'start', 'page_size': 2}, content_type='application/json', **headers).json()
        self.assertIsNone(first['total'])
        second = self.external.post(self.query_path(), {'cursor': first['next_cursor'], 'page_size': 2}, content_type='application/json', **headers).json()
        self.assertFalse(second['has_more'])
        self.assertEqual(len(first['rows']) + len(second['rows']), 3)

    def test_readonly_methods_malformed_queries_and_indirect_reads_are_rejected(self):
        _, headers = self.issue()
        count = BusinessTableRow.objects.count()
        for payload in ({'expand': []}, {'group_by': []}, {'metrics': []}, {'page_size': 501}, {'page': 0}, {'cursor': 'wrong'}, []):
            response = self.external.post(self.query_path(), payload, content_type='application/json', **headers)
            self.assertEqual(response.status_code, 400, response.content)
        for method in ('get', 'patch', 'delete'):
            response = getattr(self.external, method)(self.query_path(), **headers)
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response['Allow'], 'POST')
        self.assertEqual(BusinessTableRow.objects.count(), count)
        response = self.external.post(self.query_path(), '{bad', content_type='application/json', **headers)
        self.assertEqual(response.status_code, 400)

    def test_oversized_ids_bodies_and_deep_json_have_json_errors_and_audit(self):
        _, headers = self.issue()
        response = self.external.post(self.query_path(project=2**100), {}, content_type='application/json', **headers)
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(APIAudit.objects.first().project_id_value)
        for payload in ('{"large":"' + 'x' * (3 * 1024 * 1024) + '"}', '{"filter":' + '[' * 2000 + '0' + ']' * 2000 + '}'):
            response = self.external.post(self.query_path(), payload, content_type='application/json', **headers)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()['code'], 'invalid_request')
            self.assertEqual(str(APIAudit.objects.first().request_id), response['X-Request-ID'])

    def test_status_changes_revision_revocation_and_rotation(self):
        key, headers = self.issue()
        path = f'{MANAGEMENT}/keys/{key.pk}/'
        response = self.manager.patch(path, {'status': 'disabled', 'revision': 1}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 401)
        self.assertEqual(self.manager.patch(path, {'status': 'active', 'revision': 1}, content_type='application/json').status_code, 409)
        self.assertEqual(self.manager.patch(path, {'status': 'active', 'revision': 2}, content_type='application/json').status_code, 200)
        result = self.manager.post(f'{path}rotate/', {'revision': 3}, content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **headers).status_code, 401)
        new_headers = {'HTTP_AUTHORIZATION': f"Bearer {result.json()['secret']}"}
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **new_headers).status_code, 200)
        new = result.json()['key']
        response = self.manager.patch(f"{MANAGEMENT}/keys/{new['id']}/", {'status': 'revoked', 'revision': 1}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.external.get(f'{BASE_PATH}/applications/', **new_headers).status_code, 401)
        self.assertEqual(self.manager.patch(path, {'status': 'active', 'revision': 4}, content_type='application/json').status_code, 400)

    def test_rate_limit_is_per_key_and_resets_after_window(self):
        key, headers = self.issue(rate_limit=1)
        url = f'{BASE_PATH}/applications/'
        self.assertEqual(self.external.get(url, **headers).status_code, 200)
        response = self.external.get(url, **headers)
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response['Retry-After']), 0)
        APIKey.objects.filter(pk=key.pk).update(window_start=timezone.now() - timedelta(seconds=61))
        self.assertEqual(self.external.get(url, **headers).status_code, 200)

    def test_options_audit_and_openapi_match_registered_public_operations(self):
        options = self.manager.get(f'{MANAGEMENT}/options/?actor_id={self.actor.pk}')
        self.assertEqual(options.status_code, 200)
        self.assertEqual([app['id'] for app in options.json()['applications']], [self.project.pk])
        _, headers = self.issue()
        response = self.external.get(f'{BASE_PATH}/openapi.json', **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), document())
        self.assertEqual(len(response.json()['paths']), 5)
        result = self.manager.get(f'{MANAGEMENT}/audit/').json()
        self.assertEqual(result['entries'][0]['event'], 'external_schema')
        self.assertNotIn(headers['HTTP_AUTHORIZATION'], json.dumps(result))


class OpenAPIConcurrencyTests(TransactionTestCase):
    def setUp(self):
        fixtures(self)

    def test_mysql_lock_enforces_shared_limit_across_connections(self):
        key, token = services.create_key(self.admin, {'name': 'Concurrent', 'actor_id': self.actor.pk,
            'kind': 'permanent', 'rate_limit': 1, 'scopes': list(services.SCOPES),
            'grants': [{'project_id': self.project.pk, 'table_id': self.table.pk}]})
        barrier = Barrier(4)
        def call():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return Client(enforce_csrf_checks=True).get(f'{BASE_PATH}/applications/', HTTP_AUTHORIZATION=f'Bearer {token}').status_code
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(pool.map(lambda _: call(), range(4)))
        self.assertEqual(sorted(statuses), [200, 429, 429, 429])
        self.assertEqual(APIAudit.objects.filter(event='external_applications').count(), 4)
