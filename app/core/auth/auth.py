from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.jwks_helpers import authenticate_request, AuthenticateRequestOptions
from app.config.settings import settings
from app.core.errors import raise_api_error, ErrorCode

clerk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)
security = HTTPBearer()

async def verify_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        token = credentials.credentials

        httpx_request = httpx.Request(
            method=request.method,
            url=str(request.url),
            headers={"Authorization": f"Bearer {token}"}
        )

        request_state = clerk.authenticate_request(
            httpx_request,
            AuthenticateRequestOptions(
                authorized_parties=settings.AUTHORIZED_PARTIES
            ),
        )

        if not request_state.is_signed_in:
            raise_api_error(ErrorCode.INVALID_TOKEN, {
                "reason": request_state.reason
            })

        payload = request_state.payload
        user_id = payload.get("sub")
        email = payload.get("email")

        if not user_id:
            raise_api_error(ErrorCode.INVALID_TOKEN)

        return {"user_id": user_id, "email": email}

    except HTTPException:
        # Re-raise our custom errors
        raise
    except Exception as e:
        raise_api_error(ErrorCode.INVALID_TOKEN)
