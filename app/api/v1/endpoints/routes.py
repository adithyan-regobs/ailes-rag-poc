from fastapi import APIRouter
from app.api.v1.endpoints import health, profile, webhook, auth, chat
# from .endpoints.websocket import websocket_endpoint


api_v1_router = APIRouter()

api_v1_router.include_router(health.router, prefix="", tags=["Health"])
api_v1_router.include_router(profile.router, prefix="", tags=["profile"])
api_v1_router.include_router(webhook.router, prefix="", tags=["webhooks"])
api_v1_router.include_router(auth.router, prefix="", tags=["auth"])
api_v1_router.include_router(chat.router, prefix="", tags=["chat"])
# api_v1_router.websocket("/ws/chat")(websocket_endpoint)
# api_v1_router.include_router()