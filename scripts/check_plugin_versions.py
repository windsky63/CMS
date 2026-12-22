"""CI guard: source changes to an existing plugin require paired version bumps."""
import argparse
import ast
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,stderr=subprocess.DEVNULL).decode('utf-8-sig')
def version(text,backend):
    if backend:
        for node in ast.walk(ast.parse(text)):
            if isinstance(node,ast.Call) and getattr(node.func,'id','')=='Plugin':
                return next((ast.literal_eval(k.value) for k in node.keywords if k.arg=='version'),'1.0.0')
    else:
        match=re.search(r"\bversion\s*:\s*['\"](\d+\.\d+\.\d+)['\"]",text)
        if match:return match[1]
    raise ValueError('Missing plugin version')

def check(base):
    if not base or set(base)=={'0'}:return []
    base=git('rev-parse','--verify',base+'^{commit}').strip()
    changed=git('diff','--name-only',base,'--','backend/plugins','frontend/src/plugins').splitlines()
    ids=set()
    for path in changed:
        parts=path.split('/')
        offset=2 if path.startswith('backend/') else 3
        if len(parts)<=offset+1 or path.endswith(('.md','.json')) or '/migrations/' in path or Path(path).name.startswith('test'):continue
        ids.add(parts[offset])
    errors=[]
    for key in ids:
        paths=[f'backend/plugins/{key}/manifest.py',f'frontend/src/plugins/{key}/manifest.js']
        try:old=[git('show',f'{base}:{path}') for path in paths]
        except subprocess.CalledProcessError:continue # Newly introduced plugins have no previous version.
        if any(not (ROOT/path).exists() for path in paths):
            errors.append(f'{key}: removing plugin code requires a separate data/route decommission plan');continue
        before=[version(text,i==0) for i,text in enumerate(old)]
        after=[version((ROOT/path).read_text(encoding='utf-8-sig'),i==0) for i,path in enumerate(paths)]
        if after[0]!=after[1] or any(tuple(map(int,after[i].split('.'))) <= tuple(map(int,before[i].split('.'))) for i in range(2)):
            errors.append(f'{key}: bump both backend and frontend versions above {before}')
    return errors

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--base',default=os.environ.get('ERP_PLUGIN_BASE',''));args=parser.parse_args()
    errors=check(args.base)
    if errors:raise SystemExit('\n'.join(errors))
    print('Plugin release versions passed')
