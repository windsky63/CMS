import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from scripts import run_dev as dev


class DevelopmentReadinessTests(unittest.TestCase):
    def backend(self):
        return {'ProcessId':1092,'ParentProcessId':42,'CommandLine':f'"{dev.PYTHON}" manage.py runserver 127.0.0.1:8001'}

    def test_process_without_listener_is_not_reported_ready(self):
        with patch.object(dev,'process_inventory',return_value=[self.backend()]),patch.object(dev,'occupied',return_value=False):
            result=dev.inspect()
        self.assertIs(result['backend'].get('Ready'),False)

    @patch.object(dev.subprocess, 'CREATE_NO_WINDOW', 0, create=True)
    def test_run_does_not_reuse_backend_without_readiness(self):
        class Lock:
            already_running=False
            def __enter__(self):return self
            def __exit__(self,*args):pass
        found={'backend':{**self.backend(),'Ready':False},'frontend':None,'events':None,'tasks':None}
        with patch.object(dev,'ConsoleLock',return_value=Lock()),patch.object(dev,'inspect',return_value=found),patch.object(dev,'occupied',return_value=False),patch.object(dev.subprocess,'Popen',side_effect=RuntimeError('stop before spawning')),patch.object(dev,'process_inventory',return_value=[self.backend()]),patch.object(dev.subprocess,'run') as stop,patch.object(dev.time,'monotonic',side_effect=[0,4]),patch('sys.stdout',new_callable=io.StringIO):
            with self.assertRaisesRegex(RuntimeError,'stop before spawning'):dev.run(no_open=True)
        self.assertTrue(any(call.args[0][:2]==['taskkill.exe','/PID'] for call in stop.call_args_list),'unhealthy backend must be recovered before launching')

    def test_unauthenticated_core_api_is_healthy_but_server_error_is_not(self):
        for code,body,ready in [(401,b'{"error":"login required"}',True),(500,b'error',False),(401,b'<html>other server</html>',False)]:
            response=HTTPError('http://127.0.0.1:8001/api/pipecloud/accounts/me/',code,'status',None,io.BytesIO(body))
            with patch.object(dev,'occupied',return_value=True),patch.object(dev,'urlopen',side_effect=response):
                self.assertIs(dev.server_ready('backend'),ready)

    def test_listener_with_http_failure_is_not_killed(self):
        found={'backend':{**self.backend(),'Ready':False}}
        with patch.object(dev,'occupied',return_value=True),patch.object(dev,'server_ready',return_value=False),patch.object(dev.time,'monotonic',side_effect=[0,4]),patch.object(dev.subprocess,'run') as stop,patch('sys.stdout',new_callable=io.StringIO):
            with self.assertRaisesRegex(RuntimeError,'core API is unhealthy'):dev.recover_backend(found)
        stop.assert_not_called()

    def test_changed_or_foreign_process_is_not_killed(self):
        found={'backend':{**self.backend(),'Ready':False}}
        foreign={**self.backend(),'CommandLine':'python.exe other_project/manage.py runserver 127.0.0.1:8001'}
        with patch.object(dev,'occupied',return_value=False),patch.object(dev,'process_inventory',return_value=[foreign]),patch.object(dev.time,'monotonic',side_effect=[0,4]),patch.object(dev.subprocess,'run') as stop,patch('sys.stdout',new_callable=io.StringIO):
            with self.assertRaisesRegex(RuntimeError,'process changed'):dev.recover_backend(found)
        stop.assert_not_called()

    def test_live_process_without_http_response_times_out(self):
        class Child:
            def poll(self):return None
        with patch.object(dev,'server_ready',return_value=False),patch.object(dev.time,'monotonic',side_effect=[0,0,2]),patch.object(dev.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'failed HTTP readiness'):dev.wait_ready('backend',Child(),timeout=1)

    def test_exited_child_cannot_be_reported_ready(self):
        class Child:
            returncode=2
            def poll(self):return 2
        with self.assertRaisesRegex(RuntimeError,'exited with code 2'):dev.wait_ready('backend',Child(),timeout=1)


if __name__=='__main__':unittest.main()
