"""One development console; reuse existing project services, own only new children."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
from urllib.request import urlopen
from urllib.error import HTTPError
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / 'backend/.venv/Scripts/python.exe'
URL = 'http://127.0.0.1:5174'
SERVER_PORTS = {'backend': 8001, 'frontend': 5174}


def process_inventory():
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
        "@(Get-CimInstance Win32_Process | Where-Object {$_.Name -in @('node.exe','python.exe')} | "
        "Select-Object ProcessId,ParentProcessId,CommandLine) | ConvertTo-Json -Compress"],
        capture_output=True, encoding='utf-8', errors='replace', check=True,
        creationflags=subprocess.CREATE_NO_WINDOW)
    values = json.loads(result.stdout or '[]')
    items = values if isinstance(values, list) else [values]
    for item in items:
        if relative_frontend_command(item.get('CommandLine')):
            item['NativeModules'] = native_modules(item['ProcessId'])
    return items


def normalized(value):
    return str(value or '').replace('\\', '/').casefold()


def relative_frontend_command(command):
    return bool(re.search(r'(?<![\w/:.\-])(?:\./)?node_modules/(?:\.bin/\.\./)?vite/bin/vite\.js(?:["\s]|$)',
                          normalized(command)))


def native_modules(process_id):
    """A relative Node command alone cannot establish which project owns it."""
    if type(process_id) is not int or process_id <= 0:
        return []
    command = ("[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
               f"@(Get-Process -Id {process_id} -ErrorAction Stop | ForEach-Object {{$_.Modules}} | "
               "Where-Object {$_.FileName -like '*.node'} | Select-Object -ExpandProperty FileName) | "
               "ConvertTo-Json -Compress")
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
            capture_output=True, encoding='utf-8', errors='replace', check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        paths = json.loads(result.stdout or '[]')
        return paths if isinstance(paths, list) else [paths]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []  # Unreadable processes are never assumed to belong to this project.


def services():
    return [
        ('backend', ROOT / 'backend', [str(PYTHON), 'manage.py', 'runserver', '127.0.0.1:8001']),
        ('frontend', ROOT / 'frontend', [os.environ.get('ComSpec', 'cmd.exe'), '/d', '/c',
            'npm.cmd run dev -- --port 5174 --strictPort']),
        ('events', ROOT / 'backend', [str(PYTHON), 'manage.py', 'process_events', '--watch']),
        ('tasks', ROOT / 'backend', [str(PYTHON), 'manage.py', 'job_worker', '--watch']),
    ]


def is_project_frontend(item):
    command = normalized(item.get('CommandLine'))
    prefix = re.escape(normalized(ROOT / 'frontend/node_modules'))
    if re.search(prefix + r'/(?:[^"\r\n]*/)?vite/bin/vite\.js(?:["\s]|$)', command):
        return True
    if not relative_frontend_command(command):
        return False
    module_prefix = normalized(ROOT / 'frontend/node_modules') + '/'
    return any(isinstance(path, str) and normalized(path).startswith(module_prefix)
               for path in item.get('NativeModules', []))


def wait_frontend_exit(process_id):
    if type(process_id) is not int or process_id <= 0:
        raise RuntimeError('Invalid frontend process ID.')
    # taskkill may return before Windows has finished unloading native modules.
    command = (f'$frontendProcess = Get-Process -Id {process_id} -ErrorAction SilentlyContinue; '
               'if ($frontendProcess -and -not $frontendProcess.WaitForExit(15000)) '
               '{ throw "Frontend did not exit; native dependencies may still be in use." }; exit 0')
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def stop_frontend_for_install():
    # Windows keeps loaded native Node modules locked until Vite exits.
    targets = [item for item in process_inventory() if is_project_frontend(item)]
    for previous in targets:
        current = next((item for item in process_inventory()
                        if item['ProcessId'] == previous['ProcessId']), None)
        if current is None:
            continue
        if not is_project_frontend(current) or current['CommandLine'] != previous['CommandLine']:
            raise RuntimeError('Frontend process changed during dependency setup. Retry startup.')
        print(f'[SETUP] Stopping project Vite PID {current["ProcessId"]} to release native dependencies; '
              'normal startup will restart it.', flush=True)
        subprocess.run(['taskkill.exe', '/PID', str(current['ProcessId']), '/T', '/F'], check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        wait_frontend_exit(current['ProcessId'])


def existing(name, inventory):
    matches = []
    for item in inventory:
        command = normalized(item['CommandLine'])
        if name == 'frontend':
            belongs = is_project_frontend(item)
            if belongs:
                port = re.search(r'--port(?:=|\s+)(\d+)', command)
                if port and port[1] != '5174':
                    raise RuntimeError(f'This project already runs Vite on port {port[1]} (PID {item["ProcessId"]}). Stop it before starting on 5174.')
        else:
            marker = {'backend': 'runserver', 'events': 'process_events', 'tasks': 'job_worker'}[name]
            belongs = normalized(PYTHON) in command and 'manage.py' in command and marker in command
            if belongs and name == 'backend' and '127.0.0.1:8001' not in command:
                continue
        if belongs:
            matches.append(item)
    ids = {item['ProcessId'] for item in matches}
    return next((item for item in matches if item['ParentProcessId'] not in ids), None)


def occupied(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def server_ready(name):
    if not occupied(SERVER_PORTS[name]):
        return False
    url = 'http://127.0.0.1:8001/api/pipecloud/accounts/me/' if name == 'backend' else URL + '/@vite/client'
    try:
        try:
            response = urlopen(url, timeout=1)
        except HTTPError as exc:
            if name != 'backend' or exc.code != 401:
                exc.close()
                return False
            response = exc  # An unauthenticated core API response proves Django is serving.
        with response:
            body = response.read(8192).decode('utf-8')
            if name == 'frontend':
                return response.status == 200 and 'vite' in body.lower()
            data = json.loads(body)
            return isinstance(data, dict) and ('error' in data or 'username' in data)
    except (OSError, ValueError):
        return False


def inspect():
    inventory = process_inventory()
    found = {name: existing(name, inventory) for name, _, _ in services()}
    for name, port in [('backend', 8001), ('frontend', 5174)]:
        if not found[name] and occupied(port):
            raise RuntimeError(f'Port {port} is occupied by a process not recognized as this project. No services were started.')
        if found[name]:
            found[name]['Ready'] = server_ready(name)
    return found


def recover_backend(found):
    previous = found['backend']
    if not previous or previous.get('Ready'):
        return
    print(f'[WAIT] backend PID {previous["ProcessId"]} exists but has not responded; checking reload grace period...', flush=True)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if server_ready('backend'):
            previous['Ready'] = True
            return
        time.sleep(0.3)
    if occupied(8001):
        raise RuntimeError('Backend port 8001 is open but its core API is unhealthy. Check the backend error output; no running listener was stopped.')
    # Revalidate the exact project command and PID before stopping an orphaned tree.
    current = existing('backend', process_inventory())
    if not current or current['ProcessId'] != previous['ProcessId'] or normalized(current['CommandLine']) != normalized(previous['CommandLine']):
        raise RuntimeError('Backend process changed during inspection. Retry startup.')
    if occupied(8001):
        raise RuntimeError('Backend began listening during inspection. Retry startup.')
    print(f'[RECOVER] Stopping inactive project backend PID {current["ProcessId"]}; port 8001 has no listener.', flush=True)
    subprocess.run(['taskkill.exe', '/PID', str(current['ProcessId']), '/T', '/F'], check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    found['backend'] = None


def wait_ready(name, child=None, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if child is not None and child.poll() is not None:
            raise RuntimeError(f'{name} exited with code {child.returncode} before becoming ready. See its output above.')
        if server_ready(name):
            print(f'[READY] {name}: HTTP verified on port {SERVER_PORTS[name]}', flush=True)
            return
        time.sleep(0.3)
    raise RuntimeError(f'{name} failed HTTP readiness on port {SERVER_PORTS[name]} within {timeout}s. See its startup output above.')


class ConsoleLock:
    def __enter__(self):
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel.CreateMutexW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel = kernel
        key = hashlib.sha256(normalized(ROOT).encode()).hexdigest()[:24]
        self.handle = kernel.CreateMutexW(None, False, f'Local\\ERPDev_{key}')
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.already_running = ctypes.get_last_error() == 183
        return self

    def __exit__(self, *_):
        self.kernel.CloseHandle(self.handle)


def output(name, stream):
    for line in stream:
        print(f'[{name}] {line.rstrip()}', flush=True)


def stop_owned(children):
    # Only the still-running Popen objects created in this invocation are owned.
    for _, child in reversed(children):
        if child.poll() is None:
            subprocess.run(['taskkill.exe', '/PID', str(child.pid), '/T', '/F'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
            child.wait(timeout=15)


def run(no_open=False):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    with ConsoleLock() as lock:
        if lock.already_running:
            print('[OK] The development console is already running. No duplicate services started.')
            return 0
        found = inspect()  # Check every service and both ports before starting children.
        recover_backend(found)
        children = []
        try:
            for name, directory, command in services():
                if found[name]:
                    if name in SERVER_PORTS:
                        wait_ready(name)
                    print(f'[REUSE] {name}: PID {found[name]["ProcessId"]}', flush=True)
                    continue
                child = subprocess.Popen(command, cwd=directory,
                    env={**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'},
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                    text=True, encoding='utf-8', errors='replace',
                    creationflags=subprocess.CREATE_NO_WINDOW)
                children.append((name, child))
                threading.Thread(target=output, args=(name, child.stdout), daemon=True).start()
                print(f'[START] {name}: PID {child.pid}', flush=True)
                if name in SERVER_PORTS:
                    wait_ready(name, child)
            print(f'Frontend: {URL}\nBackend: http://127.0.0.1:8001', flush=True)
            print('Ctrl+C stops services started by this console; reused services remain running.', flush=True)
            if not no_open:
                webbrowser.open(URL)
            next_health = time.monotonic() + 3
            missed = {name: 0 for name in SERVER_PORTS}
            while True:
                for name, child in children:
                    if child.poll() is not None:
                        raise RuntimeError(f'{name} exited with code {child.returncode}. See its output above.')
                if time.monotonic() >= next_health:
                    for name, port in SERVER_PORTS.items():
                        missed[name] = 0 if occupied(port) else missed[name] + 1
                        if missed[name] >= 3:
                            raise RuntimeError(f'{name} is no longer listening on port {port}. Restart the development console after checking its error output.')
                    next_health = time.monotonic() + 3
                time.sleep(0.5)
        except KeyboardInterrupt:
            print('\nStopping services owned by this console...', flush=True)
            return 0
        finally:
            stop_owned(children)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status', action='store_true', help='Inspect project processes and ports without starting services')
    parser.add_argument('--no-open', action='store_true', help='Do not open a browser')
    args = parser.parse_args()
    try:
        if args.status:
            found = inspect()
            print(json.dumps({**{name: item['ProcessId'] if item else None for name, item in found.items()},
                'http_ready': {name: bool(found[name] and found[name].get('Ready')) for name in SERVER_PORTS}}))
            return 0
        return run(args.no_open)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
