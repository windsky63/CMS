"""Create a paired backend/frontend plugin. Run from any directory."""
import argparse
from pathlib import Path
import re

def create(root, name, with_models=False, with_data_pack=False):
    if not re.fullmatch(r'[a-z][a-z0-9_]{1,39}', name): raise ValueError('Use a lowercase identifier (2-40 characters)')
    if name in ('form','platform','platform_core','pipecloud'): raise ValueError('Reserved platform identifier')
    backend=root/'backend/plugins'/name;frontend=root/'frontend/src/plugins'/name
    if backend.exists() or frontend.exists():raise ValueError('Plugin already exists')
    backend.mkdir(parents=True);frontend.mkdir(parents=True)
    (backend/'__init__.py').write_text('',encoding='utf-8')
    app = f'plugins.{name}.apps.PluginConfig' if with_models else ''
    (backend/'manifest.py').write_text(f'from platform_core.registry import Plugin\nplugin = Plugin(id={name!r}, django_app={app!r}, field_controls={{"{name}.note":{{"base_type":"text","validator":"plugins.{name}.validators.note"}}}}, permissions={{"{name}.view":("{name}","View {name}")}}, urls="plugins.{name}.urls", permission_rules=(("{name}/",("GET",),"{name}.view"),))\n',encoding='utf-8')
    (backend/'validators.py').write_text('def note(value):\n    if len(value)>255: raise ValueError("Maximum 255 characters")\n    return value\n',encoding='utf-8')
    (backend/'urls.py').write_text(f'from django.urls import path\nfrom .views import index\nurlpatterns = [path("{name}/",index)]\n',encoding='utf-8')
    scope = f', plugin_id="{name}"' if with_data_pack else ''
    (backend/'views.py').write_text(f'''from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.core.exceptions import PermissionDenied, ValidationError
from platform_core.context import Context
from .services import describe

@require_GET
def index(request):
    try: return JsonResponse(describe(Context.from_request(request, "{name}.view"{scope})))
    except PermissionDenied as exc: return JsonResponse({{"error":str(exc)}},status=403)
    except ValidationError as exc: return JsonResponse({{"error":";".join(exc.messages)}},status=400)
''',encoding='utf-8')
    (backend/'services.py').write_text(f'def describe(context):\n    return {{"plugin":{name!r},"project_id":context.project.pk}}\n',encoding='utf-8')
    (backend/'api.py').write_text('"""Public service contract v1. Keep cross-plugin imports here."""\nfrom .services import describe\n',encoding='utf-8')
    (backend/'tests.py').write_text('from django.test import SimpleTestCase\n\nclass PluginTests(SimpleTestCase):\n    def test_contract(self):\n        from .manifest import plugin\n        self.assertEqual(plugin.api_version, 1)\n',encoding='utf-8')
    (frontend/'manifest.js').write_text(f"export default {{id:'{name}',version:'1.0.0',apiVersion:1,fieldControls:[{{id:'{name}.note',title:'{name} note',baseType:'text',load:()=>import('./TextControl.vue')}}],designTabs:[{{id:'{name}',title:'{name}',order:100,load:()=>import('./Designer.vue')}}]}}\n",encoding='utf-8')
    (frontend/'TextControl.vue').write_text('<script setup>\ndefineProps({modelValue:[String,Number],field:Object,disabled:Boolean})\ndefineEmits(["update:modelValue"])\n</script>\n<template><v-textarea :model-value="modelValue" :label="field.label" :disabled="disabled" maxlength="255" @update:model-value="$emit(\'update:modelValue\',$event)"/></template>\n',encoding='utf-8')
    (frontend/'Designer.vue').write_text('<script setup>\ndefineProps({active:Object})\n</script>\n<template><v-card title="Plugin designer"><v-card-text>{{active?.name}}</v-card-text></v-card></template>\n',encoding='utf-8')
    if with_data_pack:
        import json
        pack_root=root/'backend/initial_data'/name;pack_root.mkdir(parents=True,exist_ok=True)
        pack={'version':1,'forms':[{'role':'documents','name':f'{name} documents','fields':[{'key':'code','label':'Code','type':'text','required':True,'unique':True}]}],'menu':['documents'],'roles':[{'key':'reader','name':'Reader','permissions':['project.view','form.view']}]}
        (pack_root/'v1.json').write_text(json.dumps(pack,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        manifest=(backend/'manifest.py').read_text(encoding='utf-8')
        manifest=manifest.replace(f'Plugin(id={name!r},',f'Plugin(id={name!r}, default_application={{"name":{name!r},"entry":"/{name}"}}, data_pack="v1.json",')
        (backend/'manifest.py').write_text(manifest,encoding='utf-8')
        manifest=(frontend/'manifest.js').read_text(encoding='utf-8')
        manifest=manifest.replace('apiVersion:1,',f'apiVersion:1,routes:[{{path:"/{name}",component:()=>import("./Workspace.vue")}}],')
        (frontend/'manifest.js').write_text(manifest,encoding='utf-8')
        (frontend/'Workspace.vue').write_text('''<script setup>
import { watch } from 'vue'
import { useRouter } from 'vue-router'
import { providePluginApplication } from '../../platform/applications'

const router = useRouter()
const { app, ready, error } = providePluginApplication()
watch(ready, active => {
  if (active) router.replace(`/apps/${app.value.id}`)
})
</script>
<template>
  <v-alert v-if="error" type="error">{{ error }}</v-alert>
  <v-progress-linear v-else indeterminate />
</template>
''',encoding='utf-8')
    if with_models:
        (backend/'apps.py').write_text(f'from django.apps import AppConfig\nclass PluginConfig(AppConfig):\n    name="plugins.{name}"\n    label="erp_{name}"\n    default_auto_field="django.db.models.BigAutoField"\n',encoding='utf-8')
        (backend/'models.py').write_text('from django.db import models\nclass PluginRecord(models.Model):\n    project=models.ForeignKey("pipecloud.Project",on_delete=models.PROTECT)\n    values=models.JSONField(default=dict)\n    revision=models.PositiveIntegerField(default=1)\n',encoding='utf-8')
        (backend/'migrations').mkdir();(backend/'migrations/__init__.py').write_text('',encoding='utf-8')
    (backend/'README.md').write_text(f'# {name}\n\nPublic API: api.py. Assign a maintainer before shared development.\nNew model apps: run python manage.py makemigrations erp_{name}, then migrate.\nRun check_plugin_boundaries, pluginctl, tests and frontend build before review.\n',encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('name');parser.add_argument('--with-models',action='store_true');parser.add_argument('--with-data-pack',action='store_true');args=parser.parse_args()
    create(Path(__file__).resolve().parents[1],args.name,args.with_models,args.with_data_pack)
