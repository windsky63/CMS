import json
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from pipecloud.models import BusinessTableRow, BusinessTable, AccessRole, UserProjectRole
from pipecloud.services import business_table_storage as storage
from platform_core.context import Context
from platform_core.ai_tools import execute
from . import analytics, test_arrivals as fixtures
from .services import Repository


class ConstructionAnalyticsTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def insert(self, role, **values):
        repo=Repository(self.project,self.user,role)
        return BusinessTableRow.objects.create(table=repo.table, values={repo.binding['fields'][key]:value for key,value in values.items()})

    def request(self, options, **params):
        response=self.client.get(self.prefix+'dashboard/analytics/',{'project_id':self.project.pk,'options':json.dumps(options),**params})
        self.assertEqual(response.status_code,200,response.content)
        return response.json()

    def test_weighted_diameter_status_overlay_group_details_and_agent_preview(self):
        self.insert('WeldLibraryRow',library_seq='A',diameter='2',unit='一单元',completed_flag=False)
        self.insert('WeldLibraryRow',library_seq='B',diameter='8',unit='一单元',completed_flag=False)
        self.insert('WeldStatusRow',library_seq='A',completed_flag=True)
        options={'query':{'source':'welds','metric':'diameter_completion_rate','groupBy':'unit'}}
        result=self.request(options,details='一单元')
        self.assertEqual(result['value'],20)
        self.assertEqual(len(result['details']),2)
        count=self.request({'query':{'source':'welds','metric':'completion_rate','groupBy':'none'}})
        self.assertEqual(count['value'],50)
        preview=execute(Context(self.user,self.project),'pipecloud_analytics_query',options)
        self.assertEqual(preview['result']['value'],20)
        self.assertNotIn('plan',preview)
        catalog=self.client.get(self.prefix+'dashboard/catalog/',{'project_id':self.project.pk})
        self.assertEqual(catalog.status_code,200,catalog.content)
        self.assertEqual(len(catalog.json()['metrics']),16)

    def test_actuals_require_explicit_dates_and_empty_actuals_are_unknown(self):
        self.insert('WeldLibraryRow',library_seq='A',diameter='3',completed_flag=True)
        self.insert('WeldLibraryRow',library_seq='B',diameter='7',completed_flag=True)
        self.insert('WeldCompletionRecord',library_seq='A',completed_on='2026-12-20')
        result=self.request({'query':{'source':'actuals','metric':'completed_diameter','groupBy':'completed_date'}})
        self.assertEqual(result['value'],3)
        self.assertEqual(result['groups'][0]['label'],'2026-12-20')
        self.assertIn('1 个',result['warnings'][0])
        empty=self.request({'query':{'source':'actuals','metric':'weld_count','filters':{'date_from':'2026-12-21'}}})
        self.assertIsNone(empty['value'])

    @patch('plugins.pipecloud.analytics.timezone.localdate',return_value=date(2026,12,24))
    def test_due_overdue_comparison_and_holiday_capacity(self, _today):
        for seq, day, done in [('A','20261223',False),('B','20261224',False),('C','20261224',True),('D','20261225',False)]:
            self.insert('MasterScheduleRow',library_seq=seq,weld_date=day,diameter='10',completed_flag=done)
            self.insert('WeldLibraryRow',library_seq=seq,welding_mode='手工焊')
        self.assertEqual(self.request({'query':{'source':'plans','metric':'due_count'}})['value'],3)
        self.assertEqual(self.request({'query':{'source':'plans','metric':'overdue_count'}})['value'],1)
        self.assertAlmostEqual(self.request({'query':{'source':'plans','metric':'plan_achievement_rate'}})['value'],100/3)
        self.insert('ProjectSchedulePolicy',target_diameter='20',orders_per_day=1,skip_holidays=True,holiday_dates='["2026-12-24"]',canceled_weekend_dates='[]')
        filters={'date_from':'2026-12-23','date_to':'2026-12-24'}
        capacity=self.request({'query':{'source':'plans','metric':'capacity_load_rate','filters':filters}})
        self.assertEqual(capacity['value'],150)
        comparison=self.request({'query':{'source':'plans','metric':'weld_count','filters':{'date_from':'2026-12-24','date_to':'2026-12-24'}},'comparePrevious':True})
        self.assertEqual(comparison['comparison'],{'previous':1,'delta':1})

    def test_invalid_options_and_permissions_never_return_data(self):
        url=self.prefix+'dashboard/analytics/'
        for options in [[],{'query':{'metric':'completion_rate'},'chart':'pie'},{'query':{'source':'welds','metric':'overdue_count'}},{'query':{'metric':'weld_count'},'comparePrevious':True}]:
            response=self.client.get(url,{'project_id':self.project.pk,'options':json.dumps(options)})
            self.assertEqual(response.status_code,400,response.content)
        member=get_user_model().objects.create_user('analytics_member')
        role=AccessRole.objects.create(name='无业务数据权限',permissions=['project.view','pipecloud.view','dashboard.view'])
        UserProjectRole.objects.create(user=member,project=self.project,role=role)
        self.client.force_login(member)
        response=self.client.get(url,{'project_id':self.project.pk,'options':json.dumps({'query':{'metric':'weld_count'}})})
        self.assertEqual(response.status_code,403,response.content)
        self.assertNotIn('groups',response.json())
