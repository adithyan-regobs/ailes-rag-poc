import yaml
import logging
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from google.cloud import storage
from app.config.settings import settings

logger = logging.getLogger(__name__)


class PromptLoader:
    def __init__(self):
        self.bucket_name = settings.PROMPTS_GCS_BUCKET
        self.file_name = settings.PROMPTS_GCS_FILE
        self.cache_duration = settings.PROMPTS_CACHE_DURATION
        self._cache: Optional[Dict[str, Any]] = None
        self._cache_timestamp: Optional[datetime] = None
        self._storage_client = None

    def _get_storage_client(self):
        """Lazy load storage client"""
        if self._storage_client is None:
            self._storage_client = storage.Client()
        return self._storage_client

    def _is_cache_valid(self) -> bool:
        """Check if the cache is still valid"""
        if self._cache is None or self._cache_timestamp is None:
            return False
        
        cache_age = datetime.now() - self._cache_timestamp
        return cache_age < timedelta(seconds=self.cache_duration)

    def _load_from_gcs(self) -> Dict[str, Any]:
        """Load prompts from Google Cloud Storage"""
        try:
            logger.info(f"[PROMPT_LOADER] Attempting to load prompts from GCS bucket: {self.bucket_name}/{self.file_name}")
            client = self._get_storage_client()
            bucket = client.bucket(self.bucket_name)
            blob = bucket.blob(self.file_name)

            if not blob.exists():
                logger.error(f"[PROMPT_LOADER] ERROR: Prompts file not found in GCS: {self.bucket_name}/{self.file_name}")
                raise FileNotFoundError(f"Prompts file not found in GCS: {self.bucket_name}/{self.file_name}")

            content = blob.download_as_text()
            prompts = yaml.safe_load(content)

            if not prompts:
                logger.error(f"[PROMPT_LOADER] ERROR: prompts.yaml is empty or invalid YAML")
                raise ValueError("Loaded prompts are empty or invalid")

            logger.info(f"[PROMPT_LOADER] Successfully loaded prompts from GCS, keys: {list(prompts.keys())}")
            return prompts
        except Exception as e:
            logger.error(f"[PROMPT_LOADER] ERROR: Failed to load from GCS: {e}")
            logger.info("[PROMPT_LOADER] Falling back to local prompts file")
            return self._load_from_local()

    def get_prompts(self, force_reload: bool = False) -> Dict[str, Any]:
        """Get prompts with caching"""
        try:
            # Check cache validity
            if not force_reload and self._is_cache_valid():
                logger.info("[PROMPT_LOADER] Using cached prompts")
                return self._cache

            # Load from GCS
            prompts = self._load_from_gcs()

            if not prompts:
                logger.error("[PROMPT_LOADER] ERROR: Loaded prompts are empty")
                raise ValueError("Prompts are empty after loading")

            # Update cache
            self._cache = prompts
            self._cache_timestamp = datetime.now()

            return prompts
        except Exception as e:
            logger.error(f"[PROMPT_LOADER] ERROR: Failed to get prompts: {e}")
            raise

    def get_system_message(self, chat_type: str = "general") -> str:
        """Get the system message for a specific chat type"""
        try:
            prompts = self.get_prompts()

            # Get base prompt
            base_prompt = prompts.get("prompts", {}).get("base", {}).get("system_message", "")

            if not base_prompt:
                logger.error(f"[PROMPT_LOADER] ERROR: Base system_message not found in prompts.yaml at prompts.base.system_message")
                raise ValueError("Base system message is empty")

            # Get additional context for specific chat type
            if chat_type != "general" and chat_type in prompts.get("prompts", {}):
                additional_context = prompts["prompts"][chat_type].get("additional_context", "")
                if additional_context:
                    logger.info(f"[PROMPT_LOADER] Loaded system message for chat_type={chat_type} with additional context")
                    return base_prompt + "\n\n" + additional_context

            logger.info(f"[PROMPT_LOADER] Loaded base system message for chat_type={chat_type}")
            return base_prompt
        except Exception as e:
            logger.error(f"[PROMPT_LOADER] ERROR: Failed to get system message for chat_type={chat_type}: {e}")
            raise

    def get_legal_report_prompt(self, report_type: str) -> str:
        """Get legal report prompt by type (judgment_report or explanatory_report)"""
        try:
            prompts = self.get_prompts()

            legal_reports = prompts.get("prompts", {}).get("legal_reports", {})

            if not legal_reports:
                logger.error(f"[PROMPT_LOADER] ERROR: legal_reports section not found in prompts.yaml")
                raise ValueError("Legal reports section is missing")

            report_prompt = legal_reports.get(report_type, "")

            if not report_prompt:
                logger.error(f"[PROMPT_LOADER] ERROR: Report type '{report_type}' not found in prompts.yaml at prompts.legal_reports.{report_type}")
                raise ValueError(f"Report type '{report_type}' not found")

            logger.info(f"[PROMPT_LOADER] Successfully loaded legal report prompt for type={report_type}")
            return report_prompt
        except Exception as e:
            logger.error(f"[PROMPT_LOADER] ERROR: Failed to get legal report prompt for type={report_type}: {e}")
            raise

    def reload_prompts(self) -> Dict[str, Any]:
        """Force reload prompts from GCS"""
        return self.get_prompts(force_reload=True)


# Singleton instance
prompt_loader = PromptLoader()