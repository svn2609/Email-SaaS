# main.py
import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.routes import api_router
from app.core.config import settings
from app.core.logging_handler import setup_logging
from app.db.prisma_client import connect_db, disconnect_db

# from dotenv import load_dotenv

# load_dotenv(dotenv_path=".env")

# Initialize logging
logger = setup_logging()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting application... \n\n")
    logger.info("Initiating Connection to Database !!!!")
    await connect_db()
    logger.info("Connection to Database Established Sucessfull!!!!")
    
    yield

    # Shutdown
    logger.info("Terminating Connection to Database !!!!")
    await disconnect_db()
    logger.info("Connection to Database Terminated Sucessfull!!!!")


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
    root_path=settings.ROOT_PATH,
)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error"},
    )

# # Attach middleware
# init_middleware(app)

# Include routes
app.include_router(api_router)

# Health check endpoint
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "aurinko",
        "version": "1.0.0"
    }


# Optional: run via `python main.py` instead of uvicorn CLI
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )