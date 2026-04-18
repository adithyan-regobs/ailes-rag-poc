from fastapi import FastAPI
from app.api.v1.routes import api_v1_router
from fastapi.middleware.cors import CORSMiddleware
from app.config.settings import settings
from app.database import SQLModel, engine
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import JSONResponse
from app.core.errors import ErrorCode, ErrorMessages 
import logging
import os
from contextlib import asynccontextmanager

from app.models import User, Legalfirm, Advisor, ConversationSummary
from app.core.email.notification_queue import notification_queue
from app.core.services.cron_scheduler import cron_scheduler
from app.core.services.summary_queue import summary_queue
from app.core.services.summary_cache import summary_cache
from app.core.services.metrics import metrics_collector

# Configure logging for Cloud Run
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Set specific logger levels
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)  # Reduce SQL noise
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)    # Reduce access log noise

logger = logging.getLogger(__name__)
logger.info("Starting Ailes Backend API")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan event handler for startup and shutdown"""
    # Startup
    await notification_queue.start()
    logger.info("Notification queue worker started")
    
    # Start CRON scheduler for automatic user sync
    await cron_scheduler.start()
    logger.info("CRON scheduler started for automatic user sync")
    
    # Start summary queue
    await summary_queue.start()
    logger.info("Summary queue started for event-driven conversation summaries")
    
    # Start summary cache
    await summary_cache.start()
    logger.info("Summary cache started with in-memory caching")
    
    # Start metrics collector
    await metrics_collector.start()
    logger.info("Metrics collector started for performance monitoring")
    
    yield
    
    # Shutdown
    await notification_queue.stop()
    logger.info("Notification queue worker stopped")
    
    await cron_scheduler.stop()
    logger.info("CRON scheduler stopped")
    
    # Stop summary queue
    await summary_queue.stop()
    logger.info("Summary queue stopped")
    
    # Stop summary cache
    await summary_cache.stop()
    logger.info("Summary cache stopped")
    
    # Stop metrics collector
    await metrics_collector.stop()
    logger.info("Metrics collector stopped")

app = FastAPI(
    title = "Winuyar Backend API",
    description = "Winuyar Backend API",
    version = "0.0.1",
    lifespan=lifespan
)

origins = [
    "http://localhost:3000","https://winuyar-ailes-frontend.vercel.app", "https://winuyar-ailes-frontend-dev.vercel.app"
]

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_, exc):
    """Handle all HTTP exceptions with our standard """
    if hasattr(exc, 'detail') and isinstance(exc.detail, dict) and 'error_code' in exc.detail:
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.detail
        )
        
    status_to_error_code = {
        401: ErrorCode.INVALID_TOKEN,
        403: ErrorCode.ROLE_MISMATCH,
        404: ErrorCode.RESOURCE_NOT_FOUND,
        500: ErrorCode.INTERNAL_ERROR,
        503: ErrorCode.SERVICE_UNAVAILABLE,
    }
    
    error_code = status_to_error_code.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
    error_response = ErrorMessages.get_error_response(error_code)
    
    if hasattr(exc, 'detail'):
        error_response['developer_message'] = str(exc.detail)

    return JSONResponse(
        status_code = exc.status_code,
        content = error_response
    )
    
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_, exc):
    """Handle validation errors with our standard format"""
    return JSONResponse(
        status_code=400,
        content={
            "error_code": "400",
            "message": "Invalid request data",
            "developer_message": str(exc),
            "validation_errors": exc.errors()
        }
    )



app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")
