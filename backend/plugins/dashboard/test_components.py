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
