"""Terminate orphan calculations and reclaim their one private scratch directory.

The platform supervisor may terminate execute_job without running its finally
blocks. The computation process therefore watches an OS handle to its parent.
Only on parent loss does it launch a tiny janitor, which waits for this process
to exit before removing the validated, server-created temporary directory.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time


def filesystem_path(path):
    """Keep valid source names usable even when Windows MAX_PATH is disabled."""
    value = os.path.abspath(path)
    if os.name == 'nt' and not value.startswith('\\\\?\\'):
        value = '\\\\?\\UNC\\' + value[2:] if value.startswith('\\\\') else '\\\\?\\' + value
    return Path(value)


def process_handle(pid):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
    if not handle and ctypes.get_last_error() != 87:  # process already exited
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def wait_handle(handle, milliseconds):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    result = kernel.WaitForSingleObject(handle, milliseconds)
    if result == 0xFFFFFFFF:
        raise ctypes.WinError(ctypes.get_last_error())
    return result == 0


def close_handle(handle):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.CloseHandle(handle)


def scratch_root(path):
    root = Path(path)
    temporary = Path(tempfile.gettempdir()).resolve()
    if root.is_symlink() or root.resolve().parent != temporary or not root.name.startswith('erp-design-'):
        raise ValueError('Refusing to clean a directory outside this task scratch scope')
    return root.resolve()


def reclaim(path, worker_pid):
    root = scratch_root(path)
    if os.name == 'nt':
        handle = process_handle(worker_pid)
        if handle:
            try:
                if not wait_handle(handle, 10000):
                    return
            finally:
                close_handle(handle)
    else:
        # The calculation exits immediately after launching us. This wait also
        # covers filesystem handles held during interpreter termination.
        time.sleep(.5)
    for attempt in range(20):
        try:
            shutil.rmtree(filesystem_path(root))
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(.2)


def watch_parent(parent_pid, root):
    if type(parent_pid) is not int or parent_pid <= 0:
        raise ValueError('Missing calculation parent identity')
    root = scratch_root(root)
    # Obtain the handle before heavy scientific-library imports begin. A handle
    # identifies this process instance even if Windows later reuses its PID.
    handle = process_handle(parent_pid) if os.name == 'nt' else None

    def monitor():
        try:
            if os.name == 'nt':
                while handle and not wait_handle(handle, 500):
                    pass
            else:
                while os.getppid() == parent_pid:
                    time.sleep(.5)
            subprocess.Popen([sys.executable, '-m', 'plugins.pcf_idf.process_guard', str(root), str(os.getpid())],
                             cwd=Path(__file__).resolve().parents[2], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        finally:
            if handle:
                close_handle(handle)
            os._exit(70)

    Thread(target=monitor, name='calculation-parent-guard', daemon=True).start()


if __name__ == '__main__':
    reclaim(sys.argv[1], int(sys.argv[2]))
