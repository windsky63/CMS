from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase
from .registry import Plugin, validate


class PrivateFormContractTests(SimpleTestCase):
    def test_menu_callbacks_and_permissions_belong_to_their_plugin(self):
        plugin = Plugin(id='example', permissions={'example.edit':('测试','编辑')},
                        menu_node_handlers={'example':{'permission':'example.edit','delete':'plugins.example.menus.delete'}})
        self.assertEqual(validate([plugin]), (plugin,))
        for handlers in ({'other':plugin.menu_node_handlers['example']},
                         {'example':{'permission':'missing.edit','delete':'plugins.example.menus.delete'}},
                         {'example':{'permission':'example.edit','delete':'platform_core.menus.delete'}}):
            with self.assertRaises(ImproperlyConfigured):
                validate([Plugin(id='example', permissions=plugin.permissions, menu_node_handlers=handlers)])

    def test_private_form_provider_must_belong_to_its_plugin(self):
        with self.assertRaises(ImproperlyConfigured):
            validate([Plugin(id='example', private_forms='platform_core.some_provider')])
        self.assertEqual(validate([Plugin(id='example', private_forms='plugins.example.access.private_forms')])[0].id, 'example')

    def test_application_permissions_must_be_declared_by_plugin_or_platform(self):
        app = {'name': '业务应用', 'entry': '/example'}
        for codes in (('missing.view',), 'project.view'):
            with self.assertRaises(ImproperlyConfigured):
                validate([Plugin(id='example', default_application=app, application_permissions=codes)])
        plugin = Plugin(id='example', default_application=app, application_permissions=('form.view',))
        self.assertEqual(validate([plugin]), (plugin,))
