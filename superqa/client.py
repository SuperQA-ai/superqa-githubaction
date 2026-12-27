"""SuperQA API client."""

import time
import requests
from typing import Dict, Any, Optional
from pydantic import BaseModel
from . import __version__

class ExecuteRequest(BaseModel):
    """Request model for execute-now API."""
    projectName: Optional[str] = None
    testPlanName: Optional[str] = None
    projectId: Optional[str] = None
    testPlanId: Optional[str] = None
    userId: Optional[str] = None
    environmentName: Optional[str] = None
    parallelRun: Optional[bool] = None
    notification: Optional[Dict[str, Any]] = None
    uploadedVariables: Optional[Dict[str, Any]] = None

class ExecuteResponse(BaseModel):
    """Response model for execute-now API."""
    success: bool
    message: str
    data: Dict[str, Any]

class SuperQAError(Exception):
    """Base exception for SuperQA API errors."""
    pass

class AuthenticationError(SuperQAError):
    """Raised when authentication fails."""
    pass

class APIError(SuperQAError):
    """Raised when API returns an error."""
    pass

class SuperQAClient:
    """SuperQA API client."""
    
    def __init__(self, api_key: str, base_url: str = "https://app.superqa.ai", timeout: int = 300, verify_ssl: bool = True):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'User-Agent': f'SuperQA-CLI/{__version__}'
        })
    
    def _make_request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """Make HTTP request with error handling."""
        url = f"{self.base_url}{endpoint}"
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                timeout=self.timeout,
                verify=self.verify_ssl,
                **kwargs
            )
            
            if response.status_code == 401:
                raise AuthenticationError("Invalid or expired API key")
            elif response.status_code == 402:
                error_data = response.json() if response.content else {}
                raise APIError(f"Insufficient credits: {error_data.get('message', 'No credits available')}")
            elif response.status_code == 404:
                error_data = self._safe_json(response)
                raise APIError(f"Not found: {self._error_message(error_data, 'Resource not found')}")
            elif not response.ok:
                error_data = self._safe_json(response)
                raise APIError(f"API Error ({response.status_code}): {self._error_message(error_data, 'Request failed')}")
            
            return response
            
        except requests.exceptions.Timeout:
            raise SuperQAError(f"Request timed out after {self.timeout} seconds")
        except requests.exceptions.ConnectionError:
            raise SuperQAError(f"Failed to connect to {self.base_url}")
        except requests.exceptions.RequestException as e:
            raise SuperQAError(f"Request failed: {str(e)}")

    @staticmethod
    def _safe_json(response) -> Dict[str, Any]:
        try:
            payload = response.json()
            return payload if isinstance(payload, dict) else {}
        except (ValueError, TypeError):
            return {}

    @staticmethod
    def _error_message(payload: Dict[str, Any], default: str) -> str:
        value = payload.get('message') or payload.get('error') or default
        return str(value).replace('\r', ' ').replace('\n', ' ')[:500]

    @staticmethod
    def _serialize_payload(request_data: ExecuteRequest) -> Dict[str, Any]:
        if hasattr(request_data, 'model_dump'):
            return request_data.model_dump(exclude_none=True)
        return request_data.dict(exclude_none=True)
    
    def execute_now(
        self,
        project_name: str = None,
        test_plan_name: str = None,
        test_run_name: str = None,
        project_id: str = None,
        test_plan_id: str = None,
        test_run_id: str = None,
        user_id: str = None,
        environment_name: str = None,
        parallel_run: bool = None,
        notification: Dict[str, Any] = None,
        uploaded_variables: Dict[str, Any] = None,
    ) -> ExecuteResponse:
        """Execute a test plan immediately."""
        plan_name = test_plan_name or test_run_name
        plan_id = test_plan_id or test_run_id

        if not ((project_name and plan_name) or (project_id and plan_id)):
            raise ValueError(
                "Either (project_name and test_plan_name) or (project_id and test_plan_id) must be provided"
            )

        request_data = ExecuteRequest(
            projectName=project_name,
            testPlanName=plan_name,
            projectId=project_id,
            testPlanId=plan_id,
            userId=user_id,
            environmentName=environment_name,
            parallelRun=parallel_run,
            notification=notification,
            uploadedVariables=uploaded_variables,
        )

        response = self._make_request(
            method='POST',
            endpoint='/api/execute-now',
            json=self._serialize_payload(request_data),
        )
        
        return ExecuteResponse(**response.json())

    def get_execution_result(self, schedule_id: str) -> Dict[str, Any]:
        response = self._make_request('GET', f'/api/execute-now/result/{schedule_id}')
        payload = response.json()
        data = payload.get('data') if isinstance(payload, dict) else None
        if payload.get('success') is not True or not isinstance(data, dict):
            raise APIError('Backend does not support reconciled execution results')
        if str(data.get('scheduleId')) != str(schedule_id):
            raise APIError('Result belongs to a different execution')
        if not isinstance(data.get('terminal'), bool):
            raise APIError('Execution result is missing terminal state')
        return data

    def wait_for_execution(self, schedule_id: str, timeout: int = 1800,
                           poll_interval: int = 5, clock=time.monotonic,
                           sleep=time.sleep) -> Dict[str, Any]:
        deadline = clock() + timeout
        failures = 0
        while clock() < deadline:
            try:
                data = self.get_execution_result(schedule_id)
                failures = 0
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, SuperQAError) as error:
                transient = isinstance(error, SuperQAError) and str(error).startswith(
                    ('Request timed out', 'Failed to connect'))
                transient = transient or (isinstance(error, APIError) and any(
                    f'API Error ({code})' in str(error) for code in (429, 502, 503, 504)))
                if not transient or failures >= 3:
                    raise
                failures += 1
                sleep(min(poll_interval * failures, max(0, deadline - clock())))
                continue
            if data['terminal']:
                allowed = {'passed', 'failed', 'blocked', 'infrastructure_failed'}
                if data.get('status') not in allowed:
                    raise APIError('Unknown terminal execution status')
                counts = data.get('counts') or {}
                if data['status'] == 'passed' and not self._complete_pass(counts):
                    raise APIError('Incomplete execution cannot pass')
                return data
            sleep(min(poll_interval, max(0, deadline - clock())))
        return {'scheduleId': str(schedule_id), 'terminal': True, 'status': 'timed_out', 'counts': {}}

    @staticmethod
    def _complete_pass(counts: Dict[str, Any]) -> bool:
        return (isinstance(counts.get('total'), int) and counts['total'] > 0
                and counts.get('passed') == counts['total']
                and all(counts.get(key, 0) == 0 for key in
                        ('failed', 'warning', 'skipped', 'blocked', 'pending')))

    def create_protect_run(self, **context) -> Dict[str, Any]:
        response = self._make_request('POST', '/api/protect/runs', json=context)
        payload = response.json()
        data = payload.get('data') if isinstance(payload, dict) else None
        if payload.get('success') is not True or not isinstance(data, dict) or not data.get('protectRunId'):
            raise APIError('Backend did not return a valid Protect run')
        return data

    def get_protect_run(self, protect_run_id: str) -> Dict[str, Any]:
        response = self._make_request('GET', f'/api/protect/runs/{protect_run_id}')
        payload = response.json()
        data = payload.get('data') if isinstance(payload, dict) else None
        if payload.get('success') is not True or not isinstance(data, dict):
            raise APIError('Backend returned an invalid Protect result')
        if str(data.get('protectRunId')) != str(protect_run_id):
            raise APIError('Protect result belongs to a different run')
        return data

    def wait_for_protect_run(self, protect_run_id: str, expected_head_sha: str,
                             timeout: int = 1800, poll_interval: int = 5,
                             clock=time.monotonic, sleep=time.sleep) -> Dict[str, Any]:
        deadline = clock() + timeout
        while clock() < deadline:
            data = self.get_protect_run(protect_run_id)
            if data.get('commitSha') != expected_head_sha:
                raise APIError('Protect result belongs to a different commit')
            if data.get('terminal'):
                if data.get('result') not in {'passed', 'failed', 'review_required', 'incomplete', 'execution_error'}:
                    raise APIError('Unknown terminal Protect result')
                return data
            sleep(min(poll_interval, max(0, deadline - clock())))
        return {'protectRunId': protect_run_id, 'commitSha': expected_head_sha,
                'terminal': True, 'status': 'timed_out', 'result': 'timed_out', 'counts': {}}
    
    def test_connection(self) -> bool:
        """Test API connection and authentication."""
        try:
            self._make_request('POST', '/api/execute-now', json={})
            return True
        except (AuthenticationError, APIError):
            return False
        except SuperQAError:
            return False
