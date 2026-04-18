from sqlalchemy import TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from typing import Any, Dict, Optional
import json
from .kms_service import kms_service


class EncryptedJSONB(TypeDecorator):
    """
    Industry standard encrypted JSONB implementation following PostgreSQL best practices.
    
    - Keeps JSONB column type (no schema migration needed)
    - Stores encrypted string as JSON string value within JSONB
    - Follows PostgreSQL pgcrypto pattern for column-level encryption
    - Compatible with GCP KMS and existing database schema
    """
    
    impl = JSONB  # Keep JSONB column type - industry standard approach
    cache_ok = True
    
    def process_bind_param(self, value: Optional[Dict[str, Any]], dialect) -> Optional[str]:
        """Encrypt dictionary data and store as JSON string in JSONB"""
        if value is None:
            return None
        if not value:  # Empty dict
            return None
            
        try:
            # Convert dict to JSON string
            json_string = json.dumps(value, separators=(',', ':'), sort_keys=True)
            # Encrypt the JSON string
            encrypted_data = kms_service.encrypt_sync(json_string)
            # Return encrypted string (will be stored as JSON string in JSONB)
            return encrypted_data
        except Exception as e:
            raise ValueError(f"Failed to encrypt JSONB data: {str(e)}")
    
    def process_result_value(self, value: Optional[str], dialect) -> Optional[Dict[str, Any]]:
        """Decrypt JSON string from JSONB and parse back to dictionary"""
        if value is None:
            return {}  # Return empty dict for NULL values
            
        try:
            # If value is already a dict, it means it's unencrypted legacy data
            if isinstance(value, dict):
                return value
                
            # Decrypt the string
            decrypted_string = kms_service.decrypt_sync(value)
            if not decrypted_string:
                return {}
            # Parse JSON back to dictionary
            return json.loads(decrypted_string)
        except Exception as e:
            # If decryption fails, it might be unencrypted legacy data
            if isinstance(value, dict):
                return value
            return {}


class EncryptedJSONBNullable(TypeDecorator):
    """
    Nullable version of EncryptedJSONB for history tables.
    Follows same industry standards as EncryptedJSONB.
    """
    
    impl = JSONB  # Keep JSONB column type
    cache_ok = True
    
    def process_bind_param(self, value: Optional[Dict[str, Any]], dialect) -> Optional[str]:
        """Encrypt dictionary data and store as JSON string in JSONB"""
        if value is None:
            return None
        if not value:  # Empty dict
            return None
            
        try:
            json_string = json.dumps(value, separators=(',', ':'), sort_keys=True)
            encrypted_data = kms_service.encrypt_sync(json_string)
            return encrypted_data
        except Exception as e:
            raise ValueError(f"Failed to encrypt JSONB data: {str(e)}")
    
    def process_result_value(self, value: Optional[str], dialect) -> Optional[Dict[str, Any]]:
        """Decrypt JSON string from JSONB and parse back to dictionary"""
        if value is None:
            return None  # Return None for NULL values (history tables)
            
        try:
            # If value is already a dict, it means it's unencrypted legacy data
            if isinstance(value, dict):
                return value
                
            decrypted_string = kms_service.decrypt_sync(value)
            if not decrypted_string:
                return None
            return json.loads(decrypted_string)
        except Exception as e:
            # If decryption fails, it might be unencrypted legacy data
            if isinstance(value, dict):
                return value
            return None