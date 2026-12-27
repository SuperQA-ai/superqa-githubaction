import os
import tempfile
import unittest
from unittest.mock import patch

from superqa.cli import build_notification_payload, publish_result, write_github_output


class CliHelpersTests(unittest.TestCase):
    def test_notification_flags(self):
        self.assertEqual(build_notification_payload(skip_notifications=True), {
            'enabled': False, 'sendOnFailure': False, 'sendOnSuccess': False
        })
        self.assertEqual(
            build_notification_payload(notification_emails='qa@example.com', notify_on_success=True),
            {'enabled': True, 'sendOnFailure': True, 'sendOnSuccess': True,
             'channels': {'email': {'to': ['qa@example.com']}}},
        )

    def test_github_output_rejects_multiline_injection(self):
        with tempfile.TemporaryDirectory() as directory:
            output = os.path.join(directory, 'output')
            with patch.dict(os.environ, {'GITHUB_OUTPUT': output}, clear=True):
                write_github_output('test_result', 'passed')
                with open(output, encoding='utf-8') as output_file:
                    self.assertEqual(output_file.read(), 'test_result=passed\n')
                with self.assertRaises(ValueError):
                    write_github_output('test_result', 'passed\nforged=true')

    def test_publish_result_exposes_release_policy_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            output = os.path.join(directory, 'output')
            with patch.dict(os.environ, {'GITHUB_OUTPUT': output}, clear=True):
                publish_result({
                    'result': 'passed', 'counts': {'passed': 2, 'failed': 0},
                    'releaseDecision': {'recommendation': 'SHIP', 'confidenceScore': 100}
                })
            with open(output, encoding='utf-8') as output_file:
                written = output_file.read()
            self.assertIn('release_decision=SHIP\n', written)
            self.assertIn('confidence_score=100\n', written)


if __name__ == '__main__':
    unittest.main()
