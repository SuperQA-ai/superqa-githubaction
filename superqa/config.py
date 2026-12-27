"""
Configuration management for SuperQA CLI.
Simplified for direct API key usage only.
"""

import os
from typing import Optional

class ConfigManager:
    """Simplified configuration manager for SuperQA CLI."""
    
    def __init__(self):
        # Configuration is currently environment-only. Importing the package
        # must not write to the caller's home directory (CI containers may be
        # read-only).
        pass
    
    def get_api_key(self) -> Optional[str]:
        """Get API key from environment variable."""
        return os.getenv('SUPERQA_API_KEY')
    
    def get_base_url(self) -> str:
        """Get base URL from environment variable or default."""
        return os.getenv('SUPERQA_BASE_URL', 'https://app.superqa.ai')

    def get_environment_name(self) -> Optional[str]:
        value = os.getenv('SUPERQA_ENVIRONMENT_NAME', '').strip()
        return value or None

    def get_parallel_run(self) -> bool:
        return os.getenv('SUPERQA_PARALLEL_RUN', '').strip().lower() == 'true'

    def get_notification_json(self) -> Optional[str]:
        value = os.getenv('SUPERQA_NOTIFICATION_JSON', '').strip()
        return value or None

    def get_notification_emails(self) -> Optional[str]:
        value = os.getenv('SUPERQA_NOTIFICATION_EMAILS', '').strip()
        return value or None

    def get_notify_on_success(self) -> bool:
        return os.getenv('SUPERQA_NOTIFY_ON_SUCCESS', '').strip().lower() == 'true'

    def get_skip_notifications(self) -> bool:
        return os.getenv('SUPERQA_SKIP_NOTIFICATIONS', '').strip().lower() == 'true'
    
    def get_timeout(self) -> int:
        """Get timeout from environment variable or default."""
        try:
            return int(os.getenv('SUPERQA_TIMEOUT', '300'))
        except ValueError:
            return 300

# Global instance
config_manager = ConfigManager()
