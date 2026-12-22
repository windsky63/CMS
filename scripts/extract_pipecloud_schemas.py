"""Extract portable form schemas without importing or changing the source project."""
import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
source = Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'Vue3 Pipecloud'
path = source/'backend/pipecloud/models.py'
raw = path.read_bytes()
tree = ast.parse(raw.decode('utf-8-sig'))
excluded = {'BusinessTable','BusinessTableRow','BusinessTableKey','BusinessTableLink','AccessRole','UserProjectRole','AssistantConversationHistory','Project','ProjectDataDashboard','ProjectDashboardMember','DashboardRevision','OperationLog','ExampleDatasetInstallation'}
classes = {n.name:n for n in tree.body if isinstance(n,ast.ClassDef) and n.name not in excluded}
def literal(node, fallback=None):
    if isinstance(node,ast.Name) and node.id in ('list','dict'):return [] if node.id=='list' else {}
    try:return ast.literal_eval(node)
    except (ValueError,TypeError):return fallback
roles=[]
for name,node in classes.items():
    fields=[{'key':'record_key','label':'记录标识','type':'text','required':True,'unique':True}]
    relations={}; metadata={}; title=name
    for item in node.body:
        if isinstance(item,ast.ClassDef) and item.name=='Meta':
            for setting in item.body:
                if isinstance(setting,ast.Assign) and getattr(setting.targets[0],'id','')=='verbose_name':title=literal(setting.value,name)
        if not isinstance(item,ast.Assign) or not isinstance(item.value,ast.Call):continue
        key=getattr(item.targets[0],'id',''); call=item.value
        kind=getattr(call.func,'attr','')
        if not kind.endswith('Field') and kind!='ForeignKey':continue
        if key=='project':continue
        options={kw.arg:kw.value for kw in call.keywords}
        if literal(options.get('auto_now')) or literal(options.get('auto_now_add')):continue
        label=literal(options.get('verbose_name'),None)
        if label is None and call.args and kind not in ('ForeignKey','OneToOneField'):label=literal(call.args[0],key)
        label=label or key
        fieldtype='boolean' if kind=='BooleanField' else 'number' if kind in ('IntegerField','PositiveIntegerField','BigIntegerField','FloatField','DecimalField','PositiveSmallIntegerField','SmallIntegerField') else 'date' if kind=='DateField' else 'text'
        if kind in ('ForeignKey','OneToOneField'):
            target=call.args[0] if call.args else options.get('to'); target=literal(target,getattr(target,'id',None))
            relations[key]=target
        required = not literal(options.get('blank'),False) and not literal(options.get('null'),False) and 'default' not in options
        fields.append({'key':key,'label':label,'type':fieldtype,'required':required,'unique':kind=='OneToOneField' or literal(options.get('unique'),False)})
        if kind=='JSONField':fields[-1]['control']='pipecloud.json'
        elif kind=='DateTimeField':fields[-1]['control']='pipecloud.datetime'
        elif kind in ('PositiveIntegerField','PositiveSmallIntegerField'):fields[-1]['control']='pipecloud.positive_integer'
        elif kind in ('IntegerField','SmallIntegerField','BigIntegerField'):fields[-1]['control']='pipecloud.integer'
        metadata[key]={'source_type':kind,'default':literal(options.get('default')),'max_length':literal(options.get('max_length'))}
    for item in node.body:
        if isinstance(item,ast.ClassDef) and item.name=='Meta':
            for constraint in ast.walk(item):
                if isinstance(constraint,ast.Call) and getattr(constraint.func,'attr','')=='UniqueConstraint':
                    keys=next((literal(kw.value,[]) for kw in constraint.keywords if kw.arg=='fields'),[])
                    local=[key for key in keys if key!='project']
                    if len(local)==1:
                        for field in fields:
                            if field['key']==local[0]:field['unique']=True
    labels=set()
    for f in fields:
        if f['label'] in labels:f['label']+=f" ({f['key']})"
        labels.add(f['label'])
    if len(fields)>80:raise ValueError(f'{name}: more than 80 fields')
    roles.append({'id':name,'name':title,'fields':fields,'relations':relations,'metadata':metadata})
output=ROOT/'backend/initial_data/pipecloud/v1/catalog.json'
output.parent.mkdir(parents=True,exist_ok=True)
output.write_text(json.dumps({'format_version':1,'source':{'path':'backend/pipecloud/models.py','sha256':hashlib.sha256(raw).hexdigest()},'roles':roles},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'Extracted {len(roles)} schemas; original source unchanged')
