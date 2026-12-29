from copy import deepcopy
from django.core.exceptions import ValidationError, PermissionDenied
from django.test import TransactionTestCase
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from . import tests as fixtures
from .services import boards
from platform_core.context import Context


class BoardComponentTests(TransactionTestCase):
    setUp = fixtures.BoardTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_ranking_and_remainder(self):
        widget=deepcopy(self.widget)
        widget['query'].pop('filter')
        widget['display']=dict(sort='value',top=1,other=True)
        result=boards.metric_query(self.ctx,widget,widget['query'])
        self.assertEqual([r['value'] for r in result['groups']],[99,8])
        self.assertEqual(result['otherIndex'],1)
        widget['query']['metrics'][0]['op']='avg'
        with self.assertRaises(ValidationError):
            boards.metric_query(self.ctx,widget,widget['query'])

    def test_year_comparison_and_path(self):
        from .services.presentation import present
        result=dict(group_by=['day'],metrics=[dict(op='sum',name='amount')],groups=[
            dict(day='2025-01-01',amount=8),dict(day='2026-01-01',amount=10)])
        present(dict(chart='table',display=dict(yoy='amount'),periods=dict(day='year')),result)
        self.assertEqual(result['groups'][1]['同比'],0.25)
        self.assertIsNone(result['groups'][0]['同比'])
        widget=deepcopy(self.widget)
        widget['query']['group_by']=['category','code']
        boards.save(self.ctx,dict(revision=0,widgets=[widget]))
        data=boards.drill(self.ctx,dict(widget_id='amount',step=True,group={'category':'工程'}))
        self.assertEqual(len(data['groups']),2)
        self.assertEqual(data['group_by'],['code'])

    def test_combined_filter_and_display_format(self):
        widget = deepcopy(self.widget)
        widget['format'] = dict(digits=2, grouping=True, percent=False, unit='元')
        widget['query']['filter'] = {'all':[widget['query']['filter'],dict(field='amount',op='gte',value='5')]}
        boards.save(self.ctx, dict(revision=0,widgets=[widget]))
        self.assertEqual(boards.results(self.ctx)['results'][0]['result']['groups'][0]['value'],5.5)
        self.assertEqual(boards.drill(self.ctx,{'widget_id':'amount','group':{'category':'工程'}})['total'],1)
        for digits in (True,7,-1):
            widget['format']['digits'] = digits
            with self.assertRaises(ValidationError):
                boards.validate(self.ctx,[widget])

    def test_periods_calculations_and_linked_details(self):
        from pipecloud.services import business_tables as forms
        table=forms.save_definition(self.project,dict(name='Work',fields=[
            dict(key='code',label='编号',required=True,unique=True),
            dict(key='day',label='日期',type='date'),
            dict(key='stamp',label='时间',type='datetime'),
            dict(key='used',label='实际',type='integer'),dict(key='plan',label='计划',type='integer')]))
        for i,(day,used,plan) in enumerate([('2026-01-01',1,2),('2026-01-31',2,2),('2026-02-01',2,0),(None,None,None)]):
            forms.save_row(self.project,table.pk,dict(schemaRevision=1,values=dict(code=str(i),day=day,used=used,plan=plan,
                stamp=day+'T16:00:00Z' if day else None)))
        metrics=[dict(name='实际',op='sum',field='used'),dict(name='计划',op='sum',field='plan'),
                 dict(name='不同计划',op='distinct',field='plan'),dict(name='完成率',op='calculate',operator='/',left='实际',right='计划')]
        main=dict(id='progress',title='进度',chart='combo',table_id=table.pk,periods=dict(day='month'),
            bindings=[dict(name='日期',op='gte',field='day')],link='日期',query=dict(group_by=['day'],metrics=metrics))
        detail=dict(id='detail',title='明细',chart='details',table_id=table.pk,bindings=main['bindings'],columns_data=['code'],
            query=dict(metrics=[dict(name='数量',op='count')],filter=dict(field='used',op='gte',value=2)))
        boards.save(self.ctx,dict(revision=0,widgets=[main,detail]))
        groups=boards.results(self.ctx)['results'][0]['result']['groups']
        self.assertEqual([row['完成率'] for row in groups],[None,.75,None])
        self.assertEqual(groups[1]['不同计划'],1)
        for value,total in [(None,1),('2026-01-01',2)]:
            self.assertEqual(boards.drill(self.ctx,dict(widget_id='progress',group={'day':value}))['total'],total)
        body=dict(filters={'日期':'2026-01-02'},link=dict(id='progress',value='2026-01-01'))
        result=boards.results(self.ctx,body)['results']
        self.assertEqual(result[1]['result']['total'],1)
        self.assertEqual(result[1]['result']['rows'][0]['values'],{'code':'1'})
        self.assertEqual(boards.drill(self.ctx,dict(**body,widget_id='progress',group={'day':'2026-01-01'}))['total'],1)
        main['query']['group_by']=['stamp']
        main['bindings']=[dict(name='日期',field='stamp',op='gte')]
        for unit,expected in [('day',4),('week',4),('month',3),('quarter',2),('year',2)]:
            main['periods']={'stamp':unit}
            self.assertEqual(len(boards.metric_query(self.ctx,main,main['query'])['groups']),expected)
        main['periods']={'stamp':'month'}
        boards.save(self.ctx,dict(revision=1,widgets=[main]))
        rows=boards.drill(self.ctx,dict(widget_id='progress',group={'stamp':'2026-02-01'}))
        self.assertEqual(rows['total'],2)

    def test_export_reuses_saved_filters_and_validates_revision(self):
        from tempfile import TemporaryDirectory
        from django.test import override_settings
        from platform_core import jobs, files
        with TemporaryDirectory() as root, override_settings(PRIVATE_MEDIA_ROOT=root):
            widget={**self.widget,'bindings':[dict(name='最低',field='amount',op='gte')]}
            detail={**widget,'id':'lines','chart':'details','columns_data':['code']}
            boards.save(self.ctx,dict(revision=0,widgets=[widget,detail]))
            for key,expected in [('amount','5.5'),('lines','B')]:
                payload=dict(widget_id=key,revision=1,filters={'最低':'5'})
                job=jobs.enqueue(self.ctx,'dashboard.export',payload)
                claimed=jobs.claim()
                jobs.execute(claimed.pk,claimed.lease_token)
                job.refresh_from_db()
                self.assertEqual(job.status,'succeeded',job.error)
                self.assertEqual(job.result['rows'],1)
                _,stream=files.download(self.ctx,job.result['file_id'],job.result['file_version'])
                with stream:self.assertIn(expected,stream.read().decode('utf-8-sig'))
                with self.assertRaises(ValidationError):
                    jobs.enqueue(self.ctx,'dashboard.export',dict(payload,revision=0))

    def test_text_layout_does_not_change_content(self):
        text={'id':'heading','title':'工程说明','kind':'text','content':'<script>plain text</script>','style':'title','width':9,'height':100,'start_row':True}
        self.assertEqual(boards.validate(self.ctx,[text]),[text])

    def test_dragged_height_is_validated_and_preserved(self):
        layout={'id':'row','title':'布局','kind':'layout','columns':1,'children':[],'width':12,'height':240,'fixed_height':True}
        text={'id':'title','title':'标题','kind':'text','content':'说明','height':100,'fixed_height':True}
        layout['children']=[text]
        validated=boards.validate(self.ctx,[layout,{**self.widget,'fixed_height':True}])
        self.assertIs(validated[0]['fixed_height'],True)
        self.assertIs(validated[0]['children'][0]['fixed_height'],True)
        self.assertIs(validated[1]['fixed_height'],True)
        for value in (1,'true',None):
            with self.subTest(value=value),self.assertRaises(ValidationError):
                boards.validate(self.ctx,[{**text,'fixed_height':value}])

    def test_layout_queries_and_drills_children(self):
        layout={'id':'layout','kind':'layout','title':'分栏布局','columns':2,'children':[deepcopy(self.widget),None],'width':12,'height':160}
        saved=boards.save(self.ctx,{'revision':0,'widgets':[layout]})
        self.assertEqual(saved['widgets'][0]['children'][0]['id'],'amount')
        values=boards.results(self.ctx)['results']
        self.assertEqual([item['id'] for item in values],['amount'])
        self.assertEqual(boards.drill(self.ctx,{'widget_id':'amount','group':{'category':'工程'}})['total'],2)
        self.role.permissions=['project.view','dashboard.view']
        self.role.save()
        with self.assertRaises(PermissionDenied):
            boards.results(Context(self.user,self.project))

    def test_layout_validates_all_ids_counts_columns_and_nesting(self):
        layout={'id':'layout','kind':'layout','title':'分栏','columns':2,'children':[deepcopy(self.widget),None]}
        invalid=[
            {**layout,'columns':0}, {**layout,'columns':True}, {**layout,'children':[]},
            {**layout,'children':[deepcopy(self.widget),deepcopy(self.widget)]},
            {**layout,'children':[{**layout,'id':'nested'},None]},
        ]
        for value in invalid:
            with self.subTest(value=value),self.assertRaises(ValidationError):boards.validate(self.ctx,[value])
        widgets=[{**deepcopy(self.widget),'id':f'w{i}'} for i in range(19)]
        with self.assertRaises(ValidationError):boards.validate(self.ctx,[layout,*widgets])

    def test_new_chart_types_and_explicit_rows_roundtrip(self):
        for chart in ('metric', 'horizontal_bar', 'area', 'donut'):
            with self.subTest(chart=chart):
                widget = {**deepcopy(self.widget), 'chart': chart, 'start_row': True}
                validated = boards.validate(self.ctx, [widget])
                self.assertEqual(validated[0]['chart'], chart)
                self.assertIs(validated[0]['start_row'], True)

    def test_invalid_rows_and_unconfigured_metrics_are_rejected(self):
        for value in ('yes', 1, None, {}):
            with self.subTest(start_row=value), self.assertRaises(ValidationError):
                boards.validate(self.ctx, [{**self.widget, 'start_row': value}])
        with self.assertRaises(ValidationError):
            boards.validate(self.ctx, [{'id':'draft','title':'未配置','kind':'metric','chart':'metric'}])

    def test_new_components_still_check_form_scope(self):
        self.role.permissions=['project.view','dashboard.view']
        self.role.save()
        with self.assertRaises(PermissionDenied):
            boards.validate(Context(self.user,self.project), [{**self.widget,'chart':'area'}])
