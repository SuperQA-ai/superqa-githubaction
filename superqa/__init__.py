"""
SuperQA CLI - Simple command-line interface for SuperQA test execution.
"""

__version__ = "1.1.0"
__author__ = "SuperQA Team"
__email__ = "support@superqa.ai"

from .client import SuperQAClient, SuperQAError, AuthenticationError, APIError
from .config import ConfigManager, config_manager

__all__ = [
    "SuperQAClient",
    "SuperQAError", 
    "AuthenticationError",
    "APIError",
    "ConfigManager",
    "config_manager",
]
