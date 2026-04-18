from typing import Optional, Any, Dict
import json
from .kms_service import kms_service

class EncryptedField:
    """Descriptor for encrypted database fields"""

    def __init__(self, encrypted_field_name: str):
        self.encrypted_field_name = encrypted_field_name
        self.private_name = f"_{encrypted_field_name}"

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return getattr(obj, self.private_name, None)

    def __set__(self, obj, value):
        setattr(obj, self.private_name, value)

async def encrypt_field(value: Optional[str]) -> Optional[str]:
    """Encrypt a single field value"""
    if value is None or value == "":
        return None
    return await kms_service.encrypt(value)

async def decrypt_field(encrypted_value: Optional[str]) -> Optional[str]:
    """Decrypt a single field value"""
    if encrypted_value is None or encrypted_value == "":
        return None
    return await kms_service.decrypt(encrypted_value)

async def encrypt_json_field(data: Optional[Dict[str, Any]]) -> Optional[str]:
    """Encrypt a JSON field (for JSONB columns)"""
    if not data:
        return None
    json_string = json.dumps(data)
    return await kms_service.encrypt(json_string)

async def decrypt_json_field(encrypted_data: Optional[str]) -> Optional[Dict[str, Any]]:
    """Decrypt a JSON field back to dictionary"""
    if not encrypted_data:
        return None
    decrypted_string = await kms_service.decrypt(encrypted_data)
    if decrypted_string:
        return json.loads(decrypted_string)
    return None

# Synchronous versions for LangGraph compatibility
def encrypt_field_sync(value: Optional[str]) -> Optional[str]:
    """Synchronously encrypt a single field value"""
    if value is None or value == "":
        return None
    return kms_service.encrypt_sync(value)

def decrypt_field_sync(encrypted_value: Optional[str]) -> Optional[str]:
    """Synchronously decrypt a single field value"""
    if encrypted_value is None or encrypted_value == "":
        return None
    return kms_service.decrypt_sync(encrypted_value)

def encrypt_json_field_sync(data: Optional[Dict[str, Any]]) -> Optional[str]:
    """Synchronously encrypt a JSON field (for JSONB columns)"""
    if not data:
        return None
    json_string = json.dumps(data)
    return kms_service.encrypt_sync(json_string)

def decrypt_json_field_sync(encrypted_data: Optional[str]) -> Optional[Dict[str, Any]]:
    """Synchronously decrypt a JSON field back to dictionary"""
    if not encrypted_data:
        return None
    decrypted_string = kms_service.decrypt_sync(encrypted_data)
    if decrypted_string:
        return json.loads(decrypted_string)
    return None
