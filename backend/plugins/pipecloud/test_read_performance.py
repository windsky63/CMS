import json
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TransactionTestCase
from django.utils import timezone
from pipecloud.models import BusinessTable, BusinessTableRow
from pipecloud.services import business_table_storage
from . import test_arrivals as fixtures, arrival_queries, plan_queries, model_queries
from .services import Repository


class BusinessReadPerformanceTests(TransactionTestCase):
    setUp=fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all(): business_table_storage.drop_table(table)
        super().tearDown()

    def seed(self,repo,values):
        def mapped(value):
            result={}
            for key,item in value.items():
                target=repo.binding['fields'][key]
                result[target]=json.dumps(item) if target in repo.json_text and item is not None else item
            return result
        return BusinessTableRow.objects.bulk_create([BusinessTableRow(table=repo.table,values=mapped(value)) for value in values],batch_size=1000)

    def test_arrival_detail_ignores_more_than_50000_unrelated_rows(self):
        repo=Repository(self.project,self.user,'ArrivalMaterialRow')
        self.seed(repo,[{'record_key':f'old-{i}','source_file':'history'} for i in range(50001)])
        self.seed(repo,[{'record_key':'a','source_file':'selected'},{'record_key':'b','source_file':'selected'}])
        original=Repository.values; converted=[]
        def values(instance,row):
            converted.append(row.pk);return original(instance,row)
        with patch.object(Repository,'values',values): result=arrival_queries.materials(SimpleNamespace(project=self.project,user=self.user),{'selected'})
        self.assertEqual(len(result),2)
        self.assertEqual(len(converted),2)
        print(f'PERF arrival: 50003 stored rows, {len(converted)} converted')

    def plan(self,sheets):
        day=timezone.localdate().strftime('%Y%m%d')
        plans=Repository(self.project,self.user,'PlanRecord')
        self.seed(plans,[{'record_key':'plan','plan_key':'welding','plan_name':'焊接','plan_date':day,'plan_folder':day,'relative_path':'erp://plan',
                          'files':[{'name':'管段焊口表.xlsx','sourceKey':'src','path':'erp://file','sheets':sheets}],'summary':{},'file_count':1}])
        sources=Repository(self.project,self.user,'DataSourceFile')
        self.seed(sources,[{'record_key':'source','source_type':'plan','source_key':'src'}])
        return day

    def test_plan_sheet_filters_before_processing_limit(self):
        day=self.plan(['S'])
        repo=Repository(self.project,self.user,'WeldingPlanRow')
        self.seed(repo,[{'record_key':f'old-{i}','source_file':'history','sheet_name':'old'} for i in range(50001)])
        self.seed(repo,[{'record_key':'a','source_file':'source','sheet_name':'S','row_index':1}])
        result=plan_queries.file_payload(SimpleNamespace(project=self.project,user=self.user),'welding',{'planFolder':day,'file':'管段焊口表.xlsx'})
        self.assertEqual(result['total'],1)
        print('PERF plan: 50002 stored rows, 1 returned')

    def test_factory_converts_each_file_row_once_across_20_sheets(self):
        sheets=[f'S{i}' for i in range(20)]
        self.plan(sheets)
        repo=Repository(self.project,self.user,'WeldingPlanRow')
        self.seed(repo,[{'record_key':f'{sheet}-{i}','source_file':'source','sheet_name':sheet,'row_index':i,'material_unique_1':f'{sheet}-{i}'} for sheet in sheets for i in range(2)])
        original=Repository.values; converted=[]
        def values(instance,row):
            if instance.role=='WeldingPlanRow':converted.append(row.pk)
            return original(instance,row)
        with patch.object(Repository,'values',values): result=model_queries.factory(SimpleNamespace(project=self.project,user=self.user))
        self.assertEqual(len(result['weldingPlan']['sheets']),20)
        self.assertEqual(len(converted),40)
        self.assertEqual(result['total'],40)
        print(f'PERF factory: 20 sheets, {len(converted)} rows converted')
