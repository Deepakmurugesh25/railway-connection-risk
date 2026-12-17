"""Read-only OpenBoards connectivity test; no credentials stored or printed."""
import getpass
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

BASE = 'https://apis.deutschebahn.com/db-api-marketplace/apis/open-boards/v1'
BODY = {'stopPlaceOrStation': {'evaNumbers': ['8000152']}, 'maxViaStops': 3,
        'maxEntriesPerTransportType': 20, 'languages': ['eng']}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def utc():
    return datetime.now(timezone.utc).isoformat()

def check(client_id, secret, out, opener=None):
    opener = opener or build_opener(NoRedirect())
    report = {'source': 'DB OpenBoards production API', 'station_eva': '8000152',
              'request_body': BODY, 'started_utc': utc(), 'requests': [],
              'scope': 'Connectivity test only; not prospective validation.'}
    for endpoint in ('arrivals', 'departures'):
        row = {'endpoint': endpoint, 'requested_utc': utc()}
        req = Request(BASE + '/' + endpoint, data=json.dumps(BODY).encode(), method='POST',
                      headers={'DB-Client-Id': client_id, 'DB-Api-Key': secret,
                               'Content-Type': 'application/json', 'Accept': 'application/vnd.de.db.ris+json'})
        start = time.monotonic()
        try:
            with opener.open(req, timeout=30) as resp:
                row['http_status'] = resp.status
                raw = resp.read()
            row['received_utc'] = utc()
            if row['http_status'] == 200:
                parsed = json.loads(raw)
                if not isinstance(parsed, (dict, list)):
                    raise ValueError('Expected JSON object or array')
                # Never save a response containing either supplied credential.
                if any(v.encode() in raw for v in (client_id, secret)):
                    row['error'] = 'Response contained credential text; not saved.'
                else:
                    f = out / (endpoint + '.json')
                    f.write_bytes(raw)
                    row.update(file=f.name, sha256=hashlib.sha256(raw).hexdigest(),
                               json_type=type(parsed).__name__, top_level_keys=list(parsed) if isinstance(parsed, dict) else None)
        except HTTPError as exc:
            row.update(http_status=exc.code, error='HTTP request rejected; response body omitted.')
        except (URLError, TimeoutError, ValueError, OSError) as exc:
            row['error'] = type(exc).__name__
        row['elapsed_seconds'] = round(time.monotonic()-start, 3)
        report['requests'].append(row)
        print(f"{endpoint}: HTTP {row.get('http_status', 'unavailable')}" + ('; JSON saved' if 'file' in row else '; no JSON saved'))
        if 'error' in row:
            print('  ' + row['error'])
        if row.get('http_status') in (401, 403, 429):
            break
        time.sleep(0.5)
    report['finished_utc'] = utc()
    (out / 'connectivity_report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report

def main():
    print('DB OpenBoards | Hannover Hbf | read-only connectivity test')
    print('Review DB API and product terms before retrieving or retaining data.')
    if input('Have you reviewed the terms and are you authorised to collect the data? [yes/no] ').strip().lower() != 'yes':
        print('No API request sent.'); return 1
    if not sys.stdin.isatty():
        print('Run in an interactive Command Prompt; no credentials requested.'); return 1
    client_id = getpass.getpass('Client ID (hidden): ').strip()
    secret = getpass.getpass('Latest Client Secret (hidden): ').strip()
    if not client_id or not secret:
        print('Missing credentials; no API request sent.'); return 1
    out = Path(__file__).resolve().parent / 'openboards_evidence' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out.mkdir(parents=True, exist_ok=False)
    report = check(client_id, secret, out)
    print('Evidence saved to:', out)
    if any(r.get('http_status') == 401 for r in report['requests']):
        print('401: verify the exact matching Client ID and latest secret in DB Marketplace.')
    print('HTTP 200 alone does not establish correct train records or model compatibility.')
    return 0 if len(report['requests']) == 2 and all('file' in r for r in report['requests']) else 1

if __name__ == '__main__':
    sys.exit(main())
