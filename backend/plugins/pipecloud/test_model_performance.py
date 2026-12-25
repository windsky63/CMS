import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from django.test import SimpleTestCase
from .model_queries import spools


class ModelProjectionPerformanceTests(SimpleTestCase):
    def project(self,params):
        indices=[{'values':{'model':'active','pipeline_name':f'L-{index:04}','payload':{'file_id':index+1,'index':0}}} for index in range(501)]
        def rows(ctx,role):return None,{'IdfModelVersion':[{'values':{'status':'ready','record_key':'active'}}],'WeldLibraryRow':[],'IdfComponent':indices}[role]
        def download(*args):return None,BytesIO(json.dumps({'model':{'components':[{'id':'part','start':[0,0,0]}]}}).encode())
        with patch('plugins.pipecloud.model_queries.plan_queries.rows',side_effect=rows),patch('plugins.pipecloud.model_queries.ParseStage.objects.get'),patch('plugins.pipecloud.model_queries.files.download',side_effect=download) as reads:
            result=spools(SimpleNamespace(project=SimpleNamespace(pk=1)),params)
        print(f'PERF spool files read: {reads.call_count}')
        return result,reads.call_count

    def test_selected_spool_does_not_load_other_spools(self):
        result,reads=self.project({'structureSpool':'L0001','includeModel':'true'})
        self.assertEqual([item['spoolNo'] for item in result['spools']],['L0001'])
        self.assertEqual(reads,1)

    def test_geometry_is_loaded_only_after_spool_pagination(self):
        result,reads=self.project({'includeModel':'true','offset':'400','page_size':'2'})
        self.assertEqual(len(result['spools']),2)
        self.assertEqual(result['total'],501)
        self.assertEqual(reads,2)

    def test_summary_does_not_open_geometry_files(self):
        result,reads=self.project({'page_size':'2'})
        self.assertEqual(result['total'],501)
        self.assertEqual(reads,0)
