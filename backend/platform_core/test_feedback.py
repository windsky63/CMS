from django.http import JsonResponse
from django.test import RequestFactory, SimpleTestCase

from pipecloud.middleware import _operation_detail
from .jobs import public_error


class FeedbackTests(SimpleTestCase):
    def test_server_message_and_credentials_are_not_copied_to_audit(self):
        request = RequestFactory().post('/api/pipecloud/example/', {
            'profile': {'access_token': 'token', 'api_key': 'secret', 'newPassword': 'raw'},
            'request_id': 'untrusted', 'failure_reason': 'untrusted',
        }, content_type='application/json')
        response = JsonResponse({'error': 'Traceback: should not be copied'}, status=500)
        response['X-Request-ID'] = 'server-id'
        self.assertEqual(_operation_detail(request, response), {
            'profile': {'access_token': '***', 'api_key': '***', 'newPassword': '***'},
            'request_id': 'server-id', 'failure_reason': '服务处理异常',
        })

    def test_invalid_json_still_has_request_reference(self):
        request = RequestFactory().post('/api/pipecloud/example/', '{', content_type='application/json')
        response = JsonResponse({'error': 'invalid'}, status=400)
        response['X-Request-ID'] = 'test-id'
        self.assertEqual(_operation_detail(request, response)['request_id'], 'test-id')

    def test_worker_exceptions_do_not_replace_actionable_validation(self):
        self.assertEqual(public_error('材料已占用', 23), '材料已占用')
        for message in ['RuntimeError: secret', 'SQLSTATE 1234', 'Traceback in /tmp/source.py']:
            self.assertEqual(public_error(message, 23), '任务处理异常（任务 #23），请联系管理员核查')
