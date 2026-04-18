from fastapi import APIRouter
from app.api.v1.endpoints import health, profile, webhook, auth, chat, advisors, admin, cases, comments, qualification, form_e, reports
# from .endpoints.websocket import websocket_endpoint


api_v1_router = APIRouter()

api_v1_router.include_router(health.router, prefix="", tags=["Health"])
api_v1_router.include_router(profile.router, prefix="", tags=["profile"])
api_v1_router.include_router(webhook.router, prefix="", tags=["webhooks"])
api_v1_router.include_router(auth.router, prefix="", tags=["auth"])
api_v1_router.include_router(chat.router, prefix="", tags=["chat"])
api_v1_router.include_router(advisors.router, prefix="", tags=["advisors"])
api_v1_router.include_router(cases.router, prefix="", tags=["cases"])
api_v1_router.include_router(comments.router, prefix="", tags=["comments"])
api_v1_router.include_router(form_e.router, prefix="", tags=["form-e"])
api_v1_router.include_router(reports.router, prefix="", tags=["reports"])
api_v1_router.include_router(qualification.router, prefix="/qualification", tags=["qualification"])
api_v1_router.include_router(admin.router, prefix="/admin", tags=["admin"])
# api_v1_router.websocket("/ws/chat")(websocket_endpoint)
# api_v1_router.include_router()