import types
import unittest
from unittest.mock import Mock

from superqa.client import APIError, SuperQAClient


SCHEDULE_ID = 'a' * 24
PROTECT_ID = 'b' * 24
HEAD_SHA = 'c' * 40


def response(payload, status=200):
    result = Mock()
    result.ok = status < 400
    result.status_code = status
    result.content = b'json'
    result.json.return_value = payload
    return result


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.client = SuperQAClient('az-unit-test')

    def test_execute_now_serializes_phase_three_options(self):
        self.client.session.request = Mock(return_value=response({
            'success': True, 'message': 'started', 'data': {'scheduleId': SCHEDULE_ID}
        }))
        self.client.execute_now(
            project_name='Shop', test_plan_name='Regression',
            environment_name='staging', parallel_run=True,
            notification={'enabled': False},
        )
        payload = self.client.session.request.call_args.kwargs['json']
        self.assertEqual(payload['testPlanName'], 'Regression')
        self.assertEqual(payload['environmentName'], 'staging')
        self.assertIs(payload['parallelRun'], True)
        self.assertNotIn('testRunName', payload)

    def test_backend_error_field_is_preserved(self):
        self.client.session.request = Mock(return_value=response(
            {'error': 'Repository is not connected'}, 404))
        with self.assertRaisesRegex(APIError, 'Repository is not connected'):
            self.client.create_protect_run(repository='company/shop')

    def test_execution_wait_only_passes_complete_selection(self):
        running = {'scheduleId': SCHEDULE_ID, 'terminal': False, 'status': 'running'}
        passed = {'scheduleId': SCHEDULE_ID, 'terminal': True, 'status': 'passed',
                  'counts': {'total': 2, 'passed': 2, 'failed': 0, 'warning': 0,
                             'skipped': 0, 'blocked': 0, 'pending': 0}}
        self.client.get_execution_result = Mock(side_effect=[running, passed])
        sleeps = []
        result = self.client.wait_for_execution(
            SCHEDULE_ID, timeout=100, poll_interval=5,
            clock=lambda: 0, sleep=sleeps.append)
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(sleeps, [5])

        incomplete = dict(passed, counts=dict(passed['counts'], pending=1))
        self.client.get_execution_result = Mock(return_value=incomplete)
        with self.assertRaisesRegex(APIError, 'Incomplete'):
            self.client.wait_for_execution(SCHEDULE_ID, clock=lambda: 0)

    def test_execution_result_rejects_wrong_schedule(self):
        self.client._make_request = Mock(return_value=response({
            'success': True,
            'data': {'scheduleId': 'wrong', 'terminal': False, 'status': 'running'}
        }))
        with self.assertRaisesRegex(APIError, 'different execution'):
            self.client.get_execution_result(SCHEDULE_ID)

    def test_execution_timeout_is_not_success(self):
        times = iter([0, 1])
        result = self.client.wait_for_execution(SCHEDULE_ID, timeout=1, clock=lambda: next(times))
        self.assertEqual(result['status'], 'timed_out')

    def test_protect_create_and_wait(self):
        self.client._make_request = Mock(side_effect=[
            response({'success': True, 'data': {'protectRunId': PROTECT_ID}}),
            response({'success': True, 'data': {
                'protectRunId': PROTECT_ID, 'commitSha': HEAD_SHA,
                'terminal': True, 'status': 'completed', 'result': 'passed',
                'counts': {'passed': 3, 'failed': 0},
            }}),
        ])
        created = self.client.create_protect_run(repository='company/shop')
        result = self.client.wait_for_protect_run(
            created['protectRunId'], HEAD_SHA, clock=lambda: 0)
        self.assertEqual(result['result'], 'passed')

    def test_protect_rejects_wrong_commit(self):
        self.client.get_protect_run = Mock(return_value={
            'protectRunId': PROTECT_ID, 'commitSha': 'd' * 40,
            'terminal': True, 'result': 'passed',
        })
        with self.assertRaisesRegex(APIError, 'different commit'):
            self.client.wait_for_protect_run(PROTECT_ID, HEAD_SHA, clock=lambda: 0)

    def test_review_required_remains_nonpassing_terminal_result(self):
        self.client.get_protect_run = Mock(return_value={
            'protectRunId': PROTECT_ID, 'commitSha': HEAD_SHA,
            'terminal': True, 'result': 'review_required',
        })
        result = self.client.wait_for_protect_run(PROTECT_ID, HEAD_SHA, clock=lambda: 0)
        self.assertEqual(result['result'], 'review_required')


if __name__ == '__main__':
    unittest.main()
