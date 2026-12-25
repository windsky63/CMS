"""Copy the original PipeCloud business UI; keep authentication and management in CMS."""
from pathlib import Path
import ast,hashlib,json,re,posixpath
ROOT=Path(__file__).resolve().parents[1]
source=ROOT.parent/'Vue3 Pipecloud/frontend/src'
target=ROOT/'frontend/src/plugins/pipecloud/business'
starts=['components/AppSidebar.vue','views/PrefabWorkspace/index.vue','views/PrefabHome/index.vue','views/PlanViewer/index.vue','views/WeldLibraryViewer/index.vue','views/FileParser/index.vue','views/FileExport/index.vue','views/SpoolCheckRoute.vue','views/PrefabFactoryRoute.vue','views/SystemSettings/index.vue']
bridges={'api/http.js','services/projectState.js','services/authState.js','services/dashboardPages.js','api/assistant.js','api/assistantStream.js','components/ProjectDataDashboard.vue'}
forbidden=('views/Accounts','views/Login','views/DeveloperControls','views/DataDashboard','views/TableBuilder','components/ManagementSidebar','components/help/AssistantPanel','components/HelpCenter')
queue=[Path(p) for p in starts];seen=set();provenance=[]
pattern=re.compile(r'''(?:from\s*|import\s*\(\s*|import\s*)['"](\.[^'"\n]+)['"]''')
while queue:
    rel=queue.pop(0)
    if rel.as_posix() in seen:continue
    seen.add(rel.as_posix())
    if rel.as_posix() in bridges:continue
    if any(rel.as_posix().startswith(p) for p in forbidden):raise ValueError(f'Shared capability must use CMS instead: {rel}')
    path=source/rel
    raw=path.read_bytes();text=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','')
    for match in pattern.finditer(text):
        dep=Path(posixpath.normpath((rel.parent/ match[1]).as_posix()))
        candidates=[dep,dep.with_suffix('.js'),dep/'index.js'] if not dep.suffix else [dep]
        found=next((p for p in candidates if (source/p).is_file()),None)
        if found is None:raise ValueError(f'Unresolved {rel}: {match[1]}')
        queue.append(found)
    if rel.parts[0]!='api':
        for route in ['prefab','plans','libraries','settings','files','parser','spool-check','factory','home']:
            text=re.sub(r"(['\"`])/"+route+r"(?=[/'\"`?]|$)",lambda m:m[1]+'/pipecloud/'+route,text)
        # CMS manages these capabilities and keeps its own route namespace.
        text=text.replace('/pipecloud/libraries/table-builder','/pipecloud/forms')
        text=text.replace("'/api/pipecloud/", "'/api/pipecloud/pipecloud/business/")
    if rel.as_posix()=='services/pipecloudState.js':
        text=text.replace('ref(getInitialDeveloperMode())','ref(false)')
    if rel.as_posix()=='components/AppSidebar.vue':
        text=text.replace("to:'/dashboard',value:'/dashboard'", "to:'/dashboard',value:'/dashboard-overview'")
    if rel.as_posix()=='views/SystemSettings/index.vue':
        text=re.sub(r"<tr>\s*<th>\{\{\s*t\('(?:developerMode|managementTheme)'\)\s*\}\}</th>.*?</tr>",'',text,flags=re.S)
    if "from 'vue-router'" in text or 'from "vue-router"' in text:
        bridge=posixpath.relpath('routing.js',rel.parent.as_posix())
        if not bridge.startswith('.'):bridge='./'+bridge
        text=text.replace("from 'vue-router'",f"from '{bridge}'").replace('from "vue-router"',f"from '{bridge}'")
    output=target/rel;output.parent.mkdir(parents=True,exist_ok=True);output.write_text(text,encoding='utf-8',newline='\n')
    provenance.append({'path':rel.as_posix(),'sha256':hashlib.sha256(raw).hexdigest()})
css=(source/'style.css').read_bytes()
styles=re.sub(r'^@import[^;]+;\s*','',css.decode('utf-8-sig'),flags=re.M)
(target/'business.css').write_text('@scope (.pipecloud-shell) {\n'+styles+'\n}\n',encoding='utf-8')
provenance.append({'path':'style.css','sha256':hashlib.sha256(css).hexdigest()})
(target/'SOURCE.json').write_text(json.dumps({'source':'Vue3 Pipecloud/frontend/src','files':provenance,'bridges':sorted(seen & bridges)},indent=2)+'\n',encoding='utf-8')
navigation_source=ROOT.parent/'Vue3 Pipecloud/backend/pipecloud/views/common.py'
navigation_raw=navigation_source.read_bytes();navigation_tree=ast.parse(navigation_raw.decode('utf-8-sig'))
modules=[];actions={}
for node in navigation_tree.body:
    if not isinstance(node,ast.Assign):continue
    name=getattr(node.targets[0],'id','')
    if name=='MODULES':modules=ast.literal_eval(node.value)
    if name=='ACTIONS':
        for key,value in zip(node.value.keys,node.value.values):
            item={}
            for k,v in zip(value.keys,value.values):
                try:item[ast.literal_eval(k)]=ast.literal_eval(v)
                except (ValueError,TypeError):pass
            actions[ast.literal_eval(key)]=item
# The original summary adds these descriptors in _action_payload, outside ACTIONS.
# Extract the literal without importing or running the original backend.
action_payload=next(node for node in navigation_tree.body if isinstance(node,ast.FunctionDef) and node.name=='_action_payload')
for node in ast.walk(action_payload):
    if not isinstance(node,ast.Assign):continue
    for assigned in node.targets:
        if (isinstance(assigned,ast.Subscript) and isinstance(assigned.value,ast.Name)
                and assigned.value.id=='payload' and isinstance(assigned.slice,ast.Constant)
                and assigned.slice.value=='initializationFilters'):
            actions['prefab-weld-library']['initializationFilters']=ast.literal_eval(node.value)
if not actions['prefab-weld-library'].get('initializationFilters'):
    raise ValueError('Missing initialization filter descriptors in original summary')
navigation_target=ROOT/'backend/initial_data/pipecloud/v1/navigation.json'
navigation_target.write_text(json.dumps({'source_sha256':hashlib.sha256(navigation_raw).hexdigest(),'modules':modules,'actions':actions},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'Copied {len(provenance)} frontend files; bridges: {sorted(seen & bridges)}')
