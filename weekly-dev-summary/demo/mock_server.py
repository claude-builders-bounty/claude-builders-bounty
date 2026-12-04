#!/usr/bin/env python3
"""Local-only HTTP fixtures for the n8n demo workflow; no third-party calls."""
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import urlparse, parse_qs

now = datetime.now(timezone.utc).replace(microsecond=0)
start = now - timedelta(days=2)

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path)
        if path.path.endswith('/commits'):
            self.respond(200, [{
                'sha': '0123456789abcdef0123456789abcdef01234567',
                'commit': {'committer': {'date': start.isoformat()}, 'message': 'feat: add demo endpoint'},
                'html_url': 'https://github.com/demo/project/commit/0123456',
            }])
        elif path.path == '/search/issues':
            q = parse_qs(path.query).get('q', [''])[0]
            if 'is:pr' in q:
                items = [{
                    'id': 301, 'number': 12, 'title': 'Add project dashboard',
                    'html_url': 'https://github.com/demo/project/pull/12',
                    'closed_at': start.isoformat(), 'pull_request': {'merged_at': start.isoformat()},
                }]
            else:
                items = [{
                    'id': 201, 'number': 8, 'title': 'Fix invalid date handling',
                    'html_url': 'https://github.com/demo/project/issues/8',
                    'closed_at': start.isoformat(),
                }]
            self.respond(200, {'total_count': len(items), 'incomplete_results': False, 'items': items})
        else:
            self.respond(404, {'error': 'fixture not found'})

    def do_POST(self):
        length = int(self.headers.get('Content-Length', '0'))
        body = json.loads(self.rfile.read(length) or b'{}')
        if self.path == '/v1/messages':
            messages = body.get('messages', [])
            content = messages[0].get('content', '') if messages else ''
            marker = 'Report data:\n'
            if marker not in content:
                return self.respond(400, {'error': 'missing report data'})
            report = json.loads(content.split(marker, 1)[1])
            counts = (
                report.get('commits', {}).get('total'),
                report.get('closedIssues', {}).get('total'),
                report.get('mergedPullRequests', {}).get('total'),
            )
            if report.get('repository') != 'demo/project' or counts != (1, 1, 1):
                return self.respond(400, {'error': 'unexpected normalized report', 'counts': counts})
            self.respond(200, {'content': [{'type': 'text', 'text': 'Demo summary: one commit, one issue closed, and one pull request merged.'}], 'stop_reason': 'end_turn'})
        elif self.path == '/mail':
            print('MAIL_CAPTURE ' + json.dumps(body, ensure_ascii=False), flush=True)
            self.respond(200, {'accepted': True, 'message': 'Captured locally; no email sent.'})
        else:
            self.respond(404, {'error': 'fixture not found'})

    def log_message(self, fmt, *args):
        print('%s %s' % (self.address_string(), fmt % args), flush=True)

HTTPServer(('0.0.0.0', 8765), Handler).serve_forever()
