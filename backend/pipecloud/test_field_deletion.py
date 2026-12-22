from types import SimpleNamespace

from django.test import SimpleTestCase

from pipecloud.services.business_tables import TableError, validate_fields


class UniqueFieldProtectionTests(SimpleTestCase):
    def setUp(self):
        self.key = {'key': 'code', 'label': '编号', 'type': 'text', 'unique': True, 'required': True}
        self.other_key = {**self.key, 'key': 'other', 'label': '另一编号'}
        self.optional = {'key': 'note', 'label': '备注', 'type': 'text'}
        self.table = SimpleNamespace(fields=[self.key, self.other_key, self.optional])

    def test_cannot_remove_unique_field_even_with_another_unique_key(self):
        with self.assertRaisesMessage(TableError, '不能删除或取消唯一性'):
            validate_fields(None, [self.other_key, self.optional], self.table)

    def test_cannot_clear_unique_flag_before_deleting(self):
        with self.assertRaisesMessage(TableError, '不能删除或取消唯一性'):
            validate_fields(None, [{**self.key, 'unique': False}, self.other_key], self.table)

    def test_non_unique_field_can_be_removed_and_key_label_can_be_renamed(self):
        fields = validate_fields(None, [{**self.key, 'label': '新编号'}, self.other_key], self.table)
        self.assertEqual([field['key'] for field in fields], ['code', 'other'])
        self.assertEqual(fields[0]['label'], '新编号')
