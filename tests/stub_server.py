"""Small stand-in for the SuperQA API, used to test the built container."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

KEY = 'Bearer az-container-test'
RUN = 'a' * 24
FAILED = 'f' * 24
PROTECT = 'c' * 24
SCAN = 'd' * 24
HEAD = {}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if self.headers.get('Authorization') == KEY:
            return True
        self.reply(401, {'success': False, 'message': 'Invalid API key'})
        return False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        if not self.allowed():
            return
        if self.path == '/api/execute-now':
            run = FAILED if body.get('testPlanName') == 'failing' else RUN
            self.reply(200, {'success': True, 'message': 'ok', 'data': {
                'scheduleId': run, 'scheduleName': 'stub', 'status': 'scheduled', 'testCasesCount': 1}})
        elif self.path == '/api/protect/runs':
            HEAD['protect'] = body['headSha']
            self.reply(200, {'success': True, 'data': {'protectRunId': PROTECT}})
        elif self.path == '/api/security/static_scan':
            HEAD['scan'] = body['headSha']
            self.reply(200, {'success': True, 'data': {'scanId': SCAN}})
        else:
            self.reply(404, {'success': False, 'message': 'Not found'})

    def do_GET(self):
        if self.path == '/health':
            return self.reply(200, {})
        if not self.allowed():
            return
        if self.path.startswith('/api/execute-now/result/'):
            run = self.path.rsplit('/', 1)[1]
            bad = run == FAILED
            self.reply(200, {'success': True, 'data': {
                'scheduleId': run, 'terminal': True, 'status': 'failed' if bad else 'passed',
                'runHistoryId': 'b' * 24, 'reportUrl': 'https://app.superqa.ai/executions/stub',
                'counts': {'total': 1, 'passed': 0 if bad else 1, 'failed': 1 if bad else 0,
                           'warning': 0, 'skipped': 0, 'blocked': 0, 'pending': 0}}})
        elif self.path == f'/api/protect/runs/{PROTECT}':
            self.reply(200, {'success': True, 'data': {
                'protectRunId': PROTECT, 'commitSha': HEAD.get('protect'), 'terminal': True,
                'result': 'passed', 'counts': {'passed': 2, 'failed': 0, 'existing': 2},
                'releaseDecision': {'recommendation': 'SHIP', 'confidenceScore': 95}}})
        elif self.path == f'/api/security/scans/{SCAN}':
            self.reply(200, {'success': True, 'data': {
                'scanId': SCAN, 'commitSha': HEAD.get('scan'), 'terminal': True,
                'status': 'completed', 'summary': {'total': 3}}})
        else:
            self.reply(404, {'success': False, 'message': 'Not found'})


if __name__ == '__main__':
    HTTPServer(('0.0.0.0', int(sys.argv[1])), Handler).serve_forever()
