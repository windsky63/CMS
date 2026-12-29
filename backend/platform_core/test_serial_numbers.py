from datetime import date
from unittest.mock import patch
from django.test import TransactionTestCase
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .models import FormSerialCounter


class SerialTests(TransactionTestCase):
    def setUp(self):
        self.project = Project.objects.create(project_name='Serial')
        self.code = dict(key='code', label='编号', required=True, unique=True)
        self.serial = dict(key='sn', label='流水号', serial=dict(date='day', reset='month', digits=1, start=9))

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def save(self, code, row=None, **extra):
        return forms.save_row(self.project, self.table.pk, dict(schemaRevision=self.table.revision,
            revision=row.revision if row else None, values=dict(code=code, **extra)), row.pk if row else None)

    @patch('platform_core.serial_numbers.timezone.localdate')
    def test_period_and_rollback(self, today):
        today.return_value = date(2026,12,29)
        self.table = forms.save_definition(self.project, dict(name='T', fields=[self.code,self.serial]))
        row = self.save('A')
        self.assertEqual(row.values['sn'], '20261229-9')
        for code, extra in [('B',dict(sn='fake')), ('A',{})]:
            with self.assertRaises(forms.TableError):
                self.save(code, **extra)
        with self.assertRaises(forms.TableError):
            self.save('A',row,sn='fake')
        self.assertEqual(self.save('A',row).values['sn'], '20261229-9')
        today.return_value = date(2026,12,30)
        self.assertEqual(self.save('B').values['sn'], '20261230-10')
        today.return_value = date(2027,1,1)
        self.assertEqual(self.save('C').values['sn'], '20270101-9')
        self.assertEqual(FormSerialCounter.objects.count(), 2)

    def test_add_to_stored_table(self):
        self.table = forms.save_definition(self.project, dict(name='T', fields=[self.code]))
        old = self.save('A')
        self.table = forms.save_definition(self.project, dict(name='T', revision=self.table.revision,
            fields=[self.code, self.serial]), self.table.pk)
        self.assertIsNone(self.save('A',old).values['sn'])
        self.assertTrue(self.save('B').values['sn'].endswith('-9'))

    def test_defaults_apply_only_to_missing_values_on_creation(self):
        self.table = forms.save_definition(self.project, dict(name='Defaults',fields=[
            self.code, dict(key='flag', label='启用', type='boolean',initial=dict(mode='fixed',value=False)),
            dict(key='day', label='日期', type='date',initial=dict(mode='today'))]))
        with patch('django.utils.timezone.localdate',return_value=date(2026,12,29)):
            row = self.save('A')
        self.assertIs(row.values['flag'], False)
        self.assertEqual(row.values['day'],'2026-12-29')
        self.assertIsNone(self.save('A',row,flag=True).values['day'])
        self.assertIsNone(self.save('B',day=None).values['day'])
        with self.assertRaises(forms.TableError):
            forms.validate_fields(self.project,[self.code,dict(key='day',label='日期',type='date',initial=dict(mode='fixed',value='bad'))])

    def test_parallel_writers(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        self.table = forms.save_definition(self.project,dict(name='Concurrent',fields=[
            self.code,dict(key='sn',label='流水号',serial={})]))
        barrier = Barrier(4)
        def create(index):
            try:
                barrier.wait(timeout=10)
                return self.save(str(index)).values['sn']
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sorted(pool.map(create,range(4))),['0001','0002','0003','0004'])

    def test_invalid_rules(self):
        for rule in [dict(date='year',reset='month'),dict(step=0),dict(source='sn'),dict(digits=True)]:
            with self.assertRaises(forms.TableError):
                forms.validate_fields(self.project,[dict(self.serial,serial=rule)])
        with self.assertRaises(forms.TableError):
            forms.validate_fields(self.project,[self.serial,dict(self.serial,key='other',label='Other')])
