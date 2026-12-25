from unittest.mock import patch
from django.db import DatabaseError
from django.test import SimpleTestCase, RequestFactory
from .health import readiness


class ReadinessTests(SimpleTestCase):
    def test_database_success(self):
        with patch('platform_core.health.connection') as connection:
            response = readiness(RequestFactory().get('/health/'))
        self.assertEqual(response.status_code, 200)
        connection.cursor.return_value.__enter__.return_value.execute.assert_called_once_with('SELECT 1')

    def test_database_failure_does_not_expose_details(self):
        with patch('platform_core.health.connection') as connection:
            connection.cursor.side_effect = DatabaseError('private connection details')
            response = readiness(RequestFactory().head('/health/'))
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b'private', response.content)
