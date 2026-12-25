"""Start fresh Django processes for supported enable/disable combinations; never writes data."""
from pathlib import Path
from itertools import combinations
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
import django
django.setup()
from platform_core.registry import discover, validate
from django.core.exceptions import ImproperlyConfigured

ids=sorted(discover())
sets=[list(group) for size in range(len(ids)+1) for group in combinations(ids,size)] if len(ids)<=8 else [[],ids]
code='''
import os,json,django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
from django.conf import settings
enabled=json.loads(os.environ['ERP_PLUGIN_TEST_SET'])
settings.ERP_ENABLED_PLUGINS=enabled
django.setup()
from django.urls import resolve,Resolver404
for endpoint in ('accounts/session/', 'accounts/csrf/', 'projects/', 'business-tables/'):
    resolve('/api/pipecloud/'+endpoint)
for obsolete in ('assistant/dashboard-session/', 'assistant/csrf/'):
    try:resolve('/api/pipecloud/'+obsolete)
    except Resolver404:continue
    raise AssertionError(('obsolete route', enabled, obsolete))
probes={'approval':'workflows/definitions/','assistant':'assistant/status/','dashboard':'projects/1/data-dashboard/','listing':'projects/1/forms/1/presentation/','notifications':'notifications/','pipecloud':'pipecloud/','pcf_idf':'pcf_idf/uploads/','prefab_depth':'prefab_depth/configuration/','open_api':'open-api/v1/applications/'}
for plugin,path in probes.items():
    try:resolve('/api/pipecloud/'+path);exists=True
    except Resolver404:exists=False
    if exists!=(plugin in enabled):raise AssertionError((enabled,plugin,exists))
'''
count=0
for enabled in sets:
    try:validate([discover()[key] for key in enabled])
    except ImproperlyConfigured:continue
    result=subprocess.run([sys.executable,'-c',code],cwd=ROOT/'backend',env={**os.environ,'ERP_PLUGIN_TEST_SET':json.dumps(enabled)},capture_output=True,text=True)
    if result.returncode:raise RuntimeError(f'{enabled}: {result.stderr}')
    count+=1
print(f'Validated {count} Django plugin combinations in fresh processes')
