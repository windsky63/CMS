"""Static checks for declared cross-plugin imports and public APIs."""
import ast
from pathlib import Path
import re
from .registry import discover


def violations(root):
    root = Path(root)
    manifests = discover()
    failures = []
    for path in (root / 'backend/plugins').rglob('*.py'):
        relative = path.relative_to(root / 'backend/plugins')
        owner = relative.parts[0]
        if path.name in ('tests.py', 'manifest.py') or 'migrations' in relative.parts: continue
        if owner not in manifests: continue
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
            modules = [node.module or ''] if isinstance(node, ast.ImportFrom) and node.level == 0 else [n.name for n in node.names] if isinstance(node, ast.Import) else []
            for module in modules:
                pieces = module.split('.')
                if len(pieces) > 1 and pieces[0] == 'plugins' and pieces[1] != owner:
                    if pieces[1] not in manifests[owner].requires:
                        failures.append(f'{path}:{node.lineno}: undeclared dependency {pieces[1]}')
                    elif len(pieces) < 3 or pieces[2] != 'api':
                        failures.append(f'{path}:{node.lineno}: import public plugins.{pieces[1]}.api instead')
    for path in (root / 'frontend/src/plugins').rglob('*'):
        if path.suffix not in ('.js', '.vue'): continue
        owner = path.relative_to(root / 'frontend/src/plugins').parts[0]
        if not (root / 'frontend/src/plugins' / owner).is_dir(): continue
        for module in re.findall(r"(?:from\s*|import\s*\()['\"]([^'\"]+)", path.read_text(encoding='utf-8-sig')):
            if module.startswith('.'):
                target = (path.parent / module).resolve()
                try: other = target.relative_to(root / 'frontend/src/plugins').parts[0]
                except ValueError: continue
                if other != owner: failures.append(f'{path}: cross-plugin frontend imports must use platform extensions')
    return failures
