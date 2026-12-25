"""Verify a Docker deployment; --calculate writes sample apps only in a disposable stack."""
import argparse
from http.cookiejar import CookieJar
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, Request
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8080')
    parser.add_argument('--env-file', type=Path, default=Path('.env.docker'))
    parser.add_argument('--calculate', action='store_true')
    args = parser.parse_args()
    values = dict(line.split('=', 1) for line in args.env_file.read_text(encoding='utf-8').splitlines()
                  if line and not line.startswith('#'))
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    base = args.base_url.rstrip('/')
    api = '/api/pipecloud/'

    def request(path, data=None, content_type='application/json', expected=200):
        headers = {}
        if data is not None:
            token = request(api + 'accounts/csrf/')['token']
            headers = {'X-CSRFToken': token, 'Content-Type': content_type, 'Referer': base + '/'}
            if content_type == 'application/json':
                data = json.dumps(data).encode()
        try:
            response = opener.open(Request(base + path, data=data, headers=headers), timeout=30)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if response.status != expected:
                raise RuntimeError(f'{path}: expected {expected}, got {response.status}')
            return json.loads(body) if response.headers.get_content_type() == 'application/json' else body

    assert request('/health/')['status'] == 'ok'
    assert b'<html' in request('/prefab_depth?project_id=1').lower()
    assert request('/static/admin/css/base.css')
    request('/private_media/test.pcf', expected=404)
    request('/media/test.pcf', expected=404)
    session = request(api + 'accounts/session/', {'username': values['ERP_ADMIN_USERNAME'], 'password': values['ERP_ADMIN_PASSWORD']})
    assert session['authenticated']
    contract = request('/plugin-contracts.json')
    backend = request(api + 'platform/plugins/')
    assert {(p['id'], p['version']) for p in contract['plugins']} == {(p['id'], p['version']) for p in backend['plugins']}
    request(api + 'missing-endpoint/', expected=404)
    print('Health, SPA, static files, private-file isolation, login and plugin contracts passed.')
    if not args.calculate:
        return
    suffix = uuid.uuid4().hex[:8]
    source = request(api + 'projects/', {'name': 'Docker source ' + suffix}, expected=201)['id']
    targets = [item for item in request(api + 'projects/')['rows'] if item.get('plugin_id') == 'prefab_depth']
    if len(targets) != 1:
        raise RuntimeError('Expected the initialized singleton prefab_depth application')
    target = targets[0]['id']
    text = 'UNITS-BORE MM\nUNITS-CO-ORDS MM\nPIPELINE-REFERENCE L\n'
    for kind, start, end, identity, skey in [('PIPE', 1000, 2000, 'P', 'PIPE'), ('FLANGE', 2000, 2100, 'F', 'FLWN'), ('WELD', 2000, 2000, 'W', 'WS')]:
        text += f'{kind}\n    COMPONENT-IDENTIFIER {identity}\n    UCI {identity}\n    END-POINT {start} 0 0 100 BW\n    END-POINT {end} 0 0 100 BW\n    SKEY {skey}\n    ITEM-CODE C-{identity}\n    ITEM-DESCRIPTION {kind}\n'
    boundary = 'cms' + uuid.uuid4().hex
    multipart = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="L.pcf"\r\nContent-Type: application/octet-stream\r\n\r\n{text}\r\n--{boundary}--\r\n').encode()
    stored = request(api + f'platform/files/?project_id={source}', multipart, f'multipart/form-data; boundary={boundary}')['file']
    from urllib.parse import urlencode
    fields = {'source_project_id': source, 'files': json.dumps([{'id': stored['id'], 'revision': stored['revision'], 'unit': 'U'}]), 'options': '{}'}
    job = request(api + f'prefab_depth/runs/?project_id={target}', urlencode(fields).encode(), 'application/x-www-form-urlencoded')['job']['id']
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        detail = request(api + f'platform/jobs/{job}/?project_id={target}')['job']
        if detail['status'] == 'succeeded':
            break
        if detail['status'] in ('failed', 'cancelled'):
            raise RuntimeError(f'Calculation {detail["status"]}: {detail.get("error", "")}')
        time.sleep(2)
    else:
        raise RuntimeError('Calculation timed out')
    result = request(api + f'prefab_depth/jobs/{job}/result/?project_id={target}')
    assert result['summary']['rows'] == 1
    workbook = next(item for item in result['files'] if item['name'].endswith('.xlsx'))
    content = request(api + f'platform/files/{workbook["id"]}/content/?project_id={target}')
    assert content.startswith(b'PK')
    assert request(api + f'platform/files/?project_id={source}')['total'] == 1
    assert request(api + f'platform/jobs/?project_id={target}')['worker_online']
    print('Existing source reuse, background calculation and XLSX download passed.')


if __name__ == '__main__':
    main()
