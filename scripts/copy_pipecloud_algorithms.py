"""Copy PipeCloud's computation package; originals are read-only inputs."""
import ast
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
source=(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'Vue3 Pipecloud')/'backend/prefab_schedule'
target=ROOT/'backend/plugins/pipecloud/algorithms'
prefix='plugins.pipecloud.algorithms'
paths=[p for p in source.rglob('*.py') if '__pycache__' not in p.parts]
provenance=[]
for path in paths:
    relative=path.relative_to(source); raw=path.read_bytes(); tree=ast.parse(raw.decode('utf-8-sig'))
    def resolve(module):
        for base in [path.parent,source,source/'welding/auto_weld_schedule',source/'initialization/auto_weld_split',source/'cutting']:
            candidate=base.joinpath(*module.split('.'))
            if candidate.with_suffix('.py').is_file() or (candidate/'__init__.py').is_file():
                return prefix+'.'+'.'.join(candidate.relative_to(source).parts)
        return None
    class Rewrite(ast.NodeTransformer):
        def visit_ImportFrom(self,node):
            if not node.level and node.module:
                replacement=resolve(node.module)
                if replacement:node.module=replacement
            return node
        def visit_Import(self,node):
            for alias in node.names:
                replacement=resolve(alias.name)
                if replacement:
                    if not alias.asname:alias.asname=alias.name
                    alias.name=replacement
            return node
        def visit_If(self,node):
            if any(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Attribute) and getattr(n.value.value,'id','')=='sys' and n.value.attr=='path' for n in ast.walk(node)):
                return ast.Pass()
            return self.generic_visit(node)
    tree=Rewrite().visit(tree); ast.fix_missing_locations(tree)
    output=target/relative; output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text('# Copied and namespaced from PipeCloud; see SOURCE.json.\n'+ast.unparse(tree)+'\n',encoding='utf-8')
    provenance.append({'path':str(relative).replace('\\','/'),'sha256':hashlib.sha256(raw).hexdigest()})
for folder in [target,*[p for p in target.rglob('*') if p.is_dir()]]:
    init=folder/'__init__.py'
    if not init.exists():init.write_text('',encoding='utf-8')
(target/'SOURCE.json').write_text(json.dumps({'source':'Vue3 Pipecloud/backend/prefab_schedule','files':provenance},indent=2)+'\n',encoding='utf-8')
print(f'Copied and namespaced {len(paths)} algorithm files')
