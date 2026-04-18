from fastapi.responses import JSONResponse
from fastapi.routing import APIRouter

router = APIRouter()

@router.get("/health", tags=["Health"])
async def health_check():
    return JSONResponse(status_code=200, content={"status": "ok"})