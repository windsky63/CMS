import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from django.test import SimpleTestCase
from .model_queries import spools


class ModelProjectionPerformanceTests(SimpleTestCase):
    def project(self,params):
        indices=[{'values':{'model':'active','pipeline_name':f'L-{index:04}','payload':{'file_id':index+1,'index':0}}} for index in range(501)]
        def rows(ctx,role,*,filters=None):
            if role=='IdfComponent':self.assertEqual(filters,{'model':'active'})
            return None,{'WeldLibraryRow':[],'IdfComponent':indices}[role]
        def download(*args):return None,BytesIO(json.dumps({'model':{'components':[{'id':'part','start':[0,0,0]}]}}).encode())
        ctx=SimpleNamespace(project=SimpleNamespace(pk=1),user=SimpleNamespace(pk=1))
        with patch('plugins.pipecloud.model_queries.Repository') as repository,patch('plugins.pipecloud.model_queries.plan_queries.rows',side_effect=rows),patch('plugins.pipecloud.model_queries.ParseStage.objects.get'),patch('plugins.pipecloud.model_queries.files.download',side_effect=download) as reads:
            versions=repository.return_value
            latest=SimpleNamespace(values={'status':'ready','record_key':'active'})
            versions.matching.return_value.order_by.return_value.first.return_value=latest
            versions.values.side_effect=lambda row:row.values
            result=spools(ctx,params)
            repository.assert_called_once_with(ctx.project,ctx.user,'IdfModelVersion')
            versions.matching.assert_called_once_with({'status':'ready'})
            versions.matching.return_value.order_by.assert_called_once_with('-pk')
            versions.values.assert_called_once_with(latest)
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
