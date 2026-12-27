#!/usr/bin/env python3
"""
SuperQA CLI - Simple command-line interface for SuperQA test execution.
"""

import json
import os
import sys
import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .client import SuperQAClient, SuperQAError, AuthenticationError, APIError
from .config import config_manager
from . import __version__

console = Console()


def handle_error(error: Exception):
    """Handle and display errors in a user-friendly way."""
    if isinstance(error, AuthenticationError):
        console.print("❌ Authentication failed. Please check your API key.", style="red")
    elif isinstance(error, APIError):
        console.print(f"❌ API Error: {error}", style="red")
    elif isinstance(error, SuperQAError):
        console.print(f"❌ SuperQA Error: {error}", style="red")
    else:
        console.print(f"❌ Unexpected error: {error}", style="red")


def write_github_output(name: str, value: str) -> None:
    """Write a GitHub Actions output when running in CI."""
    value = '' if value is None else str(value)
    if '\n' in value or '\r' in value:
        raise ValueError('Invalid multiline GitHub output')
    output_file = os.environ.get('GITHUB_OUTPUT')
    if output_file:
        with open(output_file, 'a', encoding='utf-8') as fh:
            fh.write(f'{name}={value}\n')


def publish_result(data):
    """Publish the common execution outputs understood by GitHub Actions."""
    counts = data.get('counts') or {}
    status = data.get('status') or data.get('result') or 'failure'
    write_github_output('test_result', status)
    write_github_output('schedule_id', data.get('scheduleId', ''))
    write_github_output('run_history_id', data.get('runHistoryId') or data.get('testRunId') or '')
    write_github_output('report_url', data.get('reportUrl', ''))
    write_github_output('passed_count', counts.get('passed', 0))
    write_github_output('failed_count', counts.get('failed', 0))
    decision = data.get('releaseDecision') or {}
    write_github_output('release_decision', decision.get('recommendation', ''))
    write_github_output('confidence_score', decision.get('confidenceScore', ''))
    write_github_output('confidence', decision.get('confidenceScore', ''))
    risk = data.get('riskAssessment') or {}
    write_github_output('risk_level', risk.get('level', decision.get('riskLevel', '')))
    write_github_output('review_required', str(bool(data.get('reviewRequired', decision.get('reviewRequired', False)))).lower())
    write_github_output('tests_executed', counts.get('executed', counts.get('total', 0)))
    write_github_output('tests_passed', counts.get('passed', 0))
    write_github_output('tests_failed', counts.get('failed', 0))
    write_github_output('tests_generated', counts.get('generated', 0))


def build_notification_payload(
    notification_json: str = None,
    notification_emails: str = None,
    notify_on_success: bool = False,
    skip_notifications: bool = False,
):
    """Build execute-now notification payload from CLI flags."""
    if skip_notifications:
        return {
            'enabled': False,
            'sendOnFailure': False,
            'sendOnSuccess': False,
        }

    if notification_json:
        return json.loads(notification_json)

    emails = [email.strip() for email in (notification_emails or '').split(',') if email.strip()]
    if emails or notify_on_success:
        payload = {
            'enabled': True,
            'sendOnFailure': bool(emails),
            'sendOnSuccess': notify_on_success,
        }
        if emails:
            payload['channels'] = {'email': {'to': emails}}
        return payload

    return None


@click.command()
@click.option('--project-name', '-p', help='Project name')
@click.option('--test-plan-name', help='Test plan name')
@click.option('--test-run-name', '-t', help='Alias for test plan name (deprecated)')
@click.option('--project-id', help='Project ID')
@click.option('--test-plan-id', help='Test plan ID')
@click.option('--test-run-id', help='Alias for test plan ID (deprecated)')
@click.option('--environment-name', '-e', help='SuperQA environment (e.g. production, staging)')
@click.option('--parallel-run', is_flag=True, help='Run test cases in parallel')
@click.option('--notification-json', help='Notification config JSON (execute-now API shape)')
@click.option('--notification-emails', help='Comma-separated emails for failure alerts')
@click.option('--notify-on-success', is_flag=True, help='Also notify when execution succeeds')
@click.option('--skip-notifications', is_flag=True, help='Skip all execution notifications')
@click.option('--mode', type=click.Choice(['run-plan', 'protect']), default='run-plan', show_default=True)
@click.option('--wait', 'wait_for_result', is_flag=True, help='Wait for a final result and return a CI-safe exit code')
@click.option('--timeout', type=click.IntRange(1, 86400), default=1800, show_default=True,
              help='Maximum result wait in seconds')
@click.option('--poll-interval', type=click.IntRange(1, 60), default=5, show_default=True,
              help='Result polling interval in seconds')
@click.option('--repository', help='Protect repository in owner/name format')
@click.option('--pr-number', type=click.IntRange(1), help='Protect pull request number')
@click.option('--base-sha', help='Protect pull request base commit SHA')
@click.option('--head-sha', help='Protect pull request head commit SHA')
@click.option('--base-branch', help='Protect pull request base branch')
@click.option('--head-branch', help='Protect pull request head branch')
@click.option('--workflow-run-id', help='Optional CI workflow run identifier')
@click.option('--user-id', '-u', help='User ID for execution context')
@click.option('--api-key', help='SuperQA API key')
@click.option('--base-url', default='https://app.superqa.ai', help='SuperQA base URL')
@click.option('--version', is_flag=True, help='Show version and exit')
def main(
    project_name,
    test_plan_name,
    test_run_name,
    project_id,
    test_plan_id,
    test_run_id,
    environment_name,
    parallel_run,
    notification_json,
    notification_emails,
    notify_on_success,
    skip_notifications,
    mode,
    wait_for_result,
    timeout,
    poll_interval,
    repository,
    pr_number,
    base_sha,
    head_sha,
    base_branch,
    head_branch,
    workflow_run_id,
    user_id,
    api_key,
    base_url,
    version,
):
    """SuperQA CLI - Execute tests from the command line."""

    if version:
        console.print(f"SuperQA CLI v{__version__}", style="bold blue")
        return

    plan_name = test_plan_name or test_run_name
    plan_id = test_plan_id or test_run_id

    try:
        if mode == 'run-plan' and not ((project_name and plan_name) or (project_id and plan_id)):
            console.print(
                "❌ Either (--project-name and --test-plan-name) or "
                "(--project-id and --test-plan-id) must be provided",
                style="red",
            )
            console.print("\nExamples:", style="yellow")
            console.print(
                "  superqa --project-name 'MyProject' --test-plan-name 'my-test-plan' "
                "--environment-name production --api-key 'az-your-key'"
            )
            sys.exit(1)

        if not api_key:
            api_key = config_manager.get_api_key()
            if not api_key:
                console.print(
                    "❌ API key is required. Use --api-key or set SUPERQA_API_KEY environment variable.",
                    style="red",
                )
                sys.exit(1)

        environment_name = environment_name or config_manager.get_environment_name()
        parallel_run = parallel_run or config_manager.get_parallel_run()
        notification_json = notification_json or config_manager.get_notification_json()
        notification_emails = notification_emails or config_manager.get_notification_emails()
        notify_on_success = notify_on_success or config_manager.get_notify_on_success()
        skip_notifications = skip_notifications or config_manager.get_skip_notifications()
        base_url = base_url if base_url != 'https://app.superqa.ai' else config_manager.get_base_url()

        if not api_key.startswith('az-'):
            console.print("❌ Invalid API key format. API key should start with 'az-'", style="red")
            sys.exit(1)

        notification = build_notification_payload(
            notification_json=notification_json,
            notification_emails=notification_emails,
            notify_on_success=notify_on_success,
            skip_notifications=skip_notifications,
        )

        client = SuperQAClient(
            api_key=api_key,
            base_url=base_url,
            timeout=300,
            verify_ssl=True,
        )

        if mode == 'protect':
            required = {
                '--repository': repository, '--pr-number': pr_number,
                '--base-sha': base_sha, '--head-sha': head_sha,
                '--base-branch': base_branch, '--head-branch': head_branch,
            }
            missing = [name for name, value in required.items() if not value]
            if missing:
                raise click.UsageError(f"Protect mode requires {', '.join(missing)}")
            protect = client.create_protect_run(
                projectId=project_id or '',
                projectName=project_name or '',
                repository=repository, prNumber=pr_number,
                baseSha=base_sha, headSha=head_sha,
                baseBranch=base_branch, headBranch=head_branch,
                workflowRunId=workflow_run_id or '',
                environmentName=environment_name or '',
                parallelRun=parallel_run,
                notification=notification,
            )
            protect_id = str(protect['protectRunId'])
            write_github_output('protect_run_id', protect_id)
            console.print(f"Protect run started: {protect_id}", style="bold green")
            if not wait_for_result:
                write_github_output('test_result', 'initiated')
                return
            result = client.wait_for_protect_run(
                protect_id, head_sha, timeout=timeout, poll_interval=poll_interval)
            publish_result(result)
            console.print(f"Protect result: {result['result']}")
            decision = result.get('releaseDecision') or {}
            if result['result'] != 'passed' or decision.get('recommendation', 'PASS') not in ('PASS', 'SHIP'):
                raise click.exceptions.Exit(1)
            return

        run_mode = 'Parallel' if parallel_run else 'Sequential'
        env_label = environment_name or 'default'

        console.print(
            Panel.fit(
                f"🚀 [bold blue]Executing Test Plan[/bold blue]\n\n"
                f"Project: [green]{project_name or project_id}[/green]\n"
                f"Test Plan: [green]{plan_name or plan_id}[/green]\n"
                f"Environment: [green]{env_label}[/green]\n"
                f"Run Mode: [green]{run_mode}[/green]\n"
                f"API Endpoint: [blue]{base_url}[/blue]",
                title="SuperQA Execution",
            )
        )

        with console.status("[bold green]Initiating test execution..."):
            response = client.execute_now(
                project_name=project_name,
                test_plan_name=plan_name,
                project_id=project_id,
                test_plan_id=plan_id,
                user_id=user_id,
                environment_name=environment_name,
                parallel_run=parallel_run if parallel_run else None,
                notification=notification,
            )

        console.print("✅ Test execution initiated successfully!", style="bold green")
        write_github_output('test_result', 'initiated')

        data = response.data
        table = Table(title="Execution Details")
        table.add_column("Property", style="cyan")
        table.add_column("Value", style="green")

        table.add_row("Schedule ID", data.get('scheduleId', 'N/A'))
        table.add_row("Schedule Name", data.get('scheduleName', 'N/A'))
        table.add_row("Workflow Name", data.get('workflowName', 'N/A'))
        table.add_row("Status", data.get('status', 'N/A'))
        table.add_row("Test Cases Count", str(data.get('testCasesCount', 'N/A')))
        table.add_row("Execution Time", data.get('executionTime', 'N/A'))

        console.print(table)

        if wait_for_result:
            schedule_id = str(data.get('scheduleId') or '')
            if not schedule_id:
                raise APIError('Backend did not return a schedule ID')
            console.print(f"Waiting for execution {schedule_id}...")
            result = client.wait_for_execution(
                schedule_id, timeout=timeout, poll_interval=poll_interval)
            publish_result(result)
            console.print(f"Execution result: {result['status']}")
            if result['status'] != 'passed':
                raise click.exceptions.Exit(1)

    except json.JSONDecodeError:
        write_github_output('test_result', 'failure')
        console.print("❌ Invalid --notification-json. Must be valid JSON.", style="red")
        sys.exit(1)
    except click.exceptions.Exit:
        raise
    except Exception as e:
        write_github_output('test_result', 'failure')
        handle_error(e)
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n👋 Goodbye!", style="yellow")
        sys.exit(0)
    except Exception as e:
        console.print(f"❌ Unexpected error: {e}", style="red")
        sys.exit(1)
