import os

bind = '0.0.0.0:8000'
workers = int(os.environ.get('CMS_WEB_WORKERS', '2'))
timeout = int(os.environ.get('CMS_WEB_TIMEOUT', '1200'))
graceful_timeout = 30
keepalive = 5
accesslog = '-'
errorlog = '-'
worker_tmp_dir = '/tmp'
