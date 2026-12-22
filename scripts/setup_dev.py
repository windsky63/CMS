"""Check/install project dependencies using the launcher's virtual environment."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys

if __package__:
    from . import run_dev
else:
    import run_dev


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / 'frontend'
REQUIREMENTS = ROOT / 'backend' / 'requirements.txt'
STAMP = Path(sys.prefix) / 'erp-frontend-dependencies.json'


def run(command, cwd=ROOT, quiet=False):
    return subprocess.run(
        command, cwd=cwd, check=True,
        stdout=subprocess.DEVNULL if quiet else None,
        stderr=subprocess.DEVNULL if quiet else None,
    )


def check_python_packages():
    # pip is provided by venv; use its requirement parser without adding a dependency.
    from pip._vendor.packaging.requirements import Requirement

    for line in REQUIREMENTS.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        requirement = Requirement(line)
        if requirement.marker and not requirement.marker.evaluate():
            continue
        try:
            version = importlib.metadata.version(requirement.name)
        except importlib.metadata.PackageNotFoundError:
            raise RuntimeError(f'Missing Python dependency: {requirement}') from None
        if version not in requirement.specifier:
            raise RuntimeError(f'Python dependency mismatch: {requirement}, installed {version}')
    run([sys.executable, '-m', 'pip', 'check'])
    run([sys.executable, '-c', 'import django; import MySQLdb'])


def prepare(check_only=False):
    if sys.version_info < (3, 12):
        raise RuntimeError('Python 3.12 or newer is required.')
    node, npm = shutil.which('node'), shutil.which('npm.cmd' if sys.platform == 'win32' else 'npm')
    if not node or not npm:
        raise RuntimeError('Install Node.js with npm and add both to PATH.')
    version = subprocess.check_output([node, '--version'], text=True).strip()
    parts = tuple(int(v) for v in version.lstrip('v').split('.')[:3])
    if not ((parts[0] == 20 and parts >= (20, 19, 0)) or parts >= (22, 12, 0)):
        raise RuntimeError(f'Node.js {version} is unsupported; use 20.19+ in Node 20, or 22.12+.')
    lock = FRONTEND / 'package-lock.json'
    if not lock.is_file():
        raise RuntimeError('frontend/package-lock.json is required; restore the shared lock file.')

    if not check_only:
        print('[SETUP] Checking/installing Python requirements...', flush=True)
        run([sys.executable, '-m', 'pip', 'install', '-r', str(REQUIREMENTS)])
    check_python_packages()

    fingerprint = hashlib.sha256(
        (FRONTEND / 'package.json').read_bytes() + b'\0' + lock.read_bytes() + version.encode()
    ).hexdigest()
    try:
        installed_fingerprint = json.loads(STAMP.read_text(encoding='utf-8')).get('fingerprint')
    except (OSError, ValueError, AttributeError):
        installed_fingerprint = None
    dependencies_ok = (FRONTEND / 'node_modules' / '.bin' / 'vite.cmd').is_file()
    if dependencies_ok:
        try:
            run([npm, 'ls', '--depth=0'], cwd=FRONTEND, quiet=True)
        except subprocess.CalledProcessError:
            dependencies_ok = False
    if installed_fingerprint != fingerprint or not dependencies_ok:
        if check_only:
            raise RuntimeError('Frontend dependencies need synchronization. Run start-dev.cmd --setup.')
        if sys.platform == 'win32':
            run_dev.stop_frontend_for_install()
        print('[SETUP] Installing frontend dependencies from package-lock.json...', flush=True)
        run([npm, 'ci'], cwd=FRONTEND)
        run([npm, 'ls', '--depth=0'], cwd=FRONTEND, quiet=True)
        STAMP.write_text(json.dumps({'fingerprint': fingerprint}), encoding='utf-8')
    print('[OK] Python, MySQL driver and frontend dependencies are ready.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check only; do not install or write files.')
    arguments = parser.parse_args()
    try:
        prepare(arguments.check)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        sys.exit(1)
