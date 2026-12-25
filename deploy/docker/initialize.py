"""One initialization process; application containers never race migrations."""
import os
import subprocess
import sys

if os.environ.get('CMS_PUBLIC_SCHEME', 'http') not in ('http', 'https'):
    raise SystemExit('CMS_PUBLIC_SCHEME must be http or https')

for command in (['migrate', '--noinput'], ['init_erp'], ['init_admin'], ['collectstatic', '--noinput']):
    subprocess.run([sys.executable, 'manage.py', *command], check=True)
