"""Package an immutable Git revision for Docker deployment without local data."""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_PARTS = {'.git', '.dev-logs', '.superpowers', '.venv', 'node_modules', '__pycache__',
                  'dist', 'releases', 'private_media', 'staticfiles'}
REQUIRED = {'Dockerfile', 'compose.yaml', 'DEPLOY.md', '.env.docker.example',
            'scripts/create_docker_env.py', 'backend/manage.py', 'frontend/package-lock.json'}


def deploy_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or any(part in EXCLUDED_PARTS for part in path.parts):
        return False
    if path.parts[:2] == ('backend', 'file') or path.name.startswith('.plugin-state'):
        return False
    if path.name.startswith('.env') and not path.name.endswith('.example'):
        return False
    return path.suffix.lower() not in {'.pyc', '.sqlite3', '.sql', '.log', '.pem', '.key'}


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root)


def plugin_versions(files):
    versions = {}
    for name, (content, _) in files.items():
        if not re.fullmatch(r'backend/plugins/[^/]+/manifest\.py', name):
            continue
        for node in ast.walk(ast.parse(content.decode('utf-8-sig'))):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'Plugin':
                values = {item.arg: ast.literal_eval(item.value) for item in node.keywords if item.arg in {'id', 'version'}}
                versions[values['id']] = values.get('version', '1.0.0')
    return dict(sorted(versions.items()))


def digest(content):
    return hashlib.sha256(content).hexdigest()


def package(root, ref='HEAD', output=None):
    commit = git(root, 'rev-parse', '--verify', ref + '^{commit}').decode().strip()
    files = {}
    source_tar = git(root, '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', 'archive', '--format=tar', commit)
    with tarfile.open(fileobj=io.BytesIO(source_tar)) as source:
        for member in source:
            if member.isdir() or not deploy_path(member.name):
                continue
            if not member.isfile():
                raise ValueError(f'Unsupported deployment entry: {member.name}')
            files[member.name] = (source.extractfile(member).read(), 0o755 if member.mode & 0o111 else 0o644)
    missing = REQUIRED - files.keys()
    if missing:
        raise ValueError(f'Missing deployment files: {sorted(missing)}')
    if 'RELEASE.json' in files:
        raise ValueError('RELEASE.json is reserved for generated release metadata')
    created = datetime.now(timezone.utc)
    manifest = {'format': 1, 'git_commit': commit, 'created_at': created.isoformat(),
                'deployment': 'Docker Compose source; online image build required',
                'plugins': plugin_versions(files), 'files': {
                    name: {'sha256': digest(content), 'size': len(content), 'mode': oct(mode)}
                    for name, (content, mode) in sorted(files.items())}}
    files['RELEASE.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8') + b'\n', 0o644)
    stamp = created.astimezone().strftime('%Y%m%d-%H%M%S')
    destination = Path(output) if output else root / 'releases' / f'cms-deploy-{stamp}-{commit[:8]}'
    destination.mkdir(parents=True, exist_ok=False)
    basename = f'cms-deploy-{stamp}-{commit[:8]}'
    tar_path, zip_path = destination / (basename + '.tar.gz'), destination / (basename + '.zip')
    with tarfile.open(tar_path, 'w:gz', format=tarfile.PAX_FORMAT) as archive:
        for name, (content, mode) in sorted(files.items()):
            entry = tarfile.TarInfo('CMS/' + name)
            entry.size, entry.mode, entry.mtime = len(content), mode, int(created.timestamp())
            archive.addfile(entry, io.BytesIO(content))
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, (content, mode) in sorted(files.items()):
            entry = zipfile.ZipInfo('CMS/' + name, date_time=created.timetuple()[:6])
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | mode) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
    checksums = []
    for archive_path in (tar_path, zip_path):
        if archive_path == tar_path:
            with tarfile.open(archive_path) as archive:
                actual = {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}
        else:
            with zipfile.ZipFile(archive_path) as archive:
                if archive.testzip() is not None:
                    raise ValueError('Invalid ZIP checksum')
                actual = {name: archive.read(name) for name in archive.namelist()}
        expected = {'CMS/' + name: content for name, (content, _) in files.items()}
        if actual != expected:
            raise ValueError(f'Archive content mismatch: {archive_path.name}')
        checksums.append(f'{digest(archive_path.read_bytes())}  {archive_path.name}')
    (destination / 'SHA256SUMS.txt').write_text('\n'.join(checksums) + '\n', encoding='utf-8')
    (destination / 'RELEASE.json').write_bytes(files['RELEASE.json'][0])
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD', help='Committed Git revision to package')
    parser.add_argument('--output-dir', type=Path, help='New release directory; existing paths are not overwritten')
    args = parser.parse_args()
    print(package(ROOT, args.ref, args.output_dir))
