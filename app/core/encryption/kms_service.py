import base64
import logging
from typing import Optional
from google.cloud import kms
from google.api_core import exceptions as gcp_exceptions
from app.config.settings import settings

logger = logging.getLogger(__name__)

class KMSEncryptionService:
    def __init__(self):
        self.client = kms.KeyManagementServiceClient()
        self.key_path = settings.kms_key_path

    async def encrypt(self, plaintext: str) -> Optional[str]:
        """Encrypt plaintext using Cloud KMS"""
        if not plaintext:
            return None

        try:
            plaintext_bytes = plaintext.encode('utf-8')
            encrypt_request = kms.EncryptRequest(
                name=self.key_path,
                plaintext=plaintext_bytes
            )

            response = self.client.encrypt(request=encrypt_request)
            encrypted_data = base64.b64encode(response.ciphertext).decode('utf-8')

            logger.debug(f"Successfully encrypted data of length {len(plaintext)}")
            return encrypted_data

        except gcp_exceptions.GoogleAPIError as e:
            logger.error(f"KMS encryption failed: {e}")
            raise Exception(f"Encryption failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected encryption error: {e}")
            raise Exception(f"Encryption failed: {str(e)}")

    async def decrypt(self, encrypted_data: Optional[str]) -> Optional[str]:
        """Decrypt encrypted data using Cloud KMS"""
        if not encrypted_data:
            return None

        try:
            ciphertext = base64.b64decode(encrypted_data.encode('utf-8'))
            decrypt_request = kms.DecryptRequest(
                name=self.key_path,
                ciphertext=ciphertext
            )

            response = self.client.decrypt(request=decrypt_request)
            plaintext = response.plaintext.decode('utf-8')

            logger.debug("Successfully decrypted data")
            return plaintext

        except gcp_exceptions.GoogleAPIError as e:
            logger.error(f"KMS decryption failed: {e}")
            raise Exception(f"Decryption failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected decryption error: {e}")
            raise Exception(f"Decryption failed: {str(e)}")

    def encrypt_sync(self, plaintext: str) -> Optional[str]:
        """Synchronous encrypt plaintext using Cloud KMS"""
        if not plaintext:
            return None

        try:
            plaintext_bytes = plaintext.encode('utf-8')
            encrypt_request = kms.EncryptRequest(
                name=self.key_path,
                plaintext=plaintext_bytes
            )

            response = self.client.encrypt(request=encrypt_request)
            encrypted_data = base64.b64encode(response.ciphertext).decode('utf-8')

            logger.debug(f"Successfully encrypted data of length {len(plaintext)} (sync)")
            return encrypted_data

        except gcp_exceptions.GoogleAPIError as e:
            logger.error(f"KMS encryption failed (sync): {e}")
            raise Exception(f"Encryption failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected encryption error (sync): {e}")
            raise Exception(f"Encryption failed: {str(e)}")

    def decrypt_sync(self, encrypted_data: Optional[str]) -> Optional[str]:
        """Synchronous decrypt encrypted data using Cloud KMS"""
        if not encrypted_data:
            return None

        try:
            ciphertext = base64.b64decode(encrypted_data.encode('utf-8'))
            decrypt_request = kms.DecryptRequest(
                name=self.key_path,
                ciphertext=ciphertext
            )

            response = self.client.decrypt(request=decrypt_request)
            plaintext = response.plaintext.decode('utf-8')

            logger.debug("Successfully decrypted data (sync)")
            return plaintext

        except gcp_exceptions.GoogleAPIError as e:
            logger.error(f"KMS decryption failed (sync): {e}")
            raise Exception(f"Decryption failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected decryption error (sync): {e}")
            raise Exception(f"Decryption failed: {str(e)}")

# Global instance
kms_service = KMSEncryptionService()
