from datetime import timedelta
from django.utils import timezone

from . import test_plan_execution as fixtures
from django.test import TransactionTestCase
from .services import Repository


class RolloverTests(TransactionTestCase):
    setUp = fixtures.PlanExecutionTests.setUp
    file = fixtures.PlanExecutionTests.file
    upload = fixtures.PlanExecutionTests.upload
    seed = fixtures.PlanExecutionTests.seed
    submit = fixtures.PlanExecutionTests.submit
    job = fixtures.PlanExecutionTests.job
    prepare = fixtures.PlanExecutionTests.prepare
    post = fixtures.PlanExecutionTests.post

    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage as storage
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_cutting_rollover_reschedules_unstarted_welding_by_capacity_once(self):
        self.prepare()
        today = timezone.localdate()
        business_day = today.strftime('%Y%m%d')
        stage = self.job('plan', {'operation': 'future-schedule', 'options': {
            'weldStartDate': (today + timedelta(days=1)).isoformat(), 'targetDiameter': 100,
            'ordersPerDay': 1, 'maxDays': 1, 'cuttingLeadDays': 1, 'skipHolidays': False}})
        self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)
        policies = Repository(self.project, self.user, 'ProjectSchedulePolicy')
        existing = policies.rows()
        policies.save({'auto_rollover_enabled': True, 'target_diameter': 100, 'rollover_max_diameter': 300,
                       'orders_per_day': 1, 'cutting_lead_days': 1, 'skip_holidays': False},
                      row_id=existing[0]['id'] if existing else None, revision=existing[0]['revision'] if existing else None,
                      schema_revision=policies.table.revision)
        stock = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        result = self.job('rollover', {'planKey': 'cutting', 'businessDate': business_day})
        self.assertGreater(result['moveCount'], 0)
        master = Repository(self.project, self.user, 'MasterScheduleRow').rows()[0]['values']
        self.assertEqual(master['cut_date'], (today + timedelta(days=1)).strftime('%Y%m%d'))
        self.assertEqual(master['weld_date'], (today + timedelta(days=2)).strftime('%Y%m%d'))
        plans = Repository(self.project, self.user, 'PlanRecord').rows()
        repeated = self.job('rollover', {'planKey': 'cutting', 'businessDate': business_day})
        self.assertTrue(repeated['alreadyExecuted'])
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').rows(), plans)
        self.assertEqual(Repository(self.project, self.user, 'PipeMaterialRow').rows(), stock)

    def test_public_schedule_is_singleton_per_application_and_dispatches_a_worker_job(self):
        from platform_core.models import JobSchedule, Job
        from platform_core.job_worker import run_one
        url = f'{self.prefix}schedule/maintenance/?project_id={self.project.pk}'
        response = self.client.post(url, {'enabled': True}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.client.post(url, {'enabled': True}, content_type='application/json').status_code, 200)
        self.assertEqual(JobSchedule.objects.filter(project=self.project, kind='pipecloud.maintenance').count(), 1)
        schedule = JobSchedule.objects.get(project=self.project, kind='pipecloud.maintenance')
        schedule.next_run = timezone.now() - timedelta(seconds=1); schedule.save(update_fields=['next_run'])
        self.assertTrue(run_one())
        job = Job.objects.get(kind='pipecloud.maintenance')
        self.assertEqual(job.status, 'succeeded', job.error)
        self.assertTrue(job.result['businessDate'])
