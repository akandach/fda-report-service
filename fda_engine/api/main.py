"""
FastAPI Application - FDA Report Service
Provides REST API for querying FDA device events and drug-event signal detection
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from fda_engine.api.routers import device_events, analytics, health, drug_safety
from fda_engine.api.middleware import QueryPerformanceMiddleware, CacheMiddleware, CompressionMiddleware
from fda_engine.models import load_config
from fda_engine.query import DuckDBEngine

# Global state
state: Dict[str, Any] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown"""
    # Startup
    config = load_config()
    db_path = Path("fda.db")
    
    if db_path.exists():
        state["db_engine"] = DuckDBEngine(database_path=db_path)
        state["config"] = config
    else:
        state["db_engine"] = None
        state["config"] = config
    
    yield
    
    # Shutdown
    if state.get("db_engine"):
        state["db_engine"].close()


# Create FastAPI app
app = FastAPI(
    title="FDA Report Service API",
    description="""
    Enterprise-grade API for FDA device events and drug-event signal detection.
    
    ## Features
    
    * **Device Events**: Query FDA device event reports
    * **Signal Detection**: Analyze drug-event associations using FAERS data
    * **Analytics**: Pre-computed aggregations and statistics
    * **Export**: Download query results in CSV/JSON/Parquet
    
    ## Data Sources
    
    * OpenFDA Device Events
    * FAERS (FDA Adverse Event Reporting System)
    
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Performance monitoring middleware
app.add_middleware(QueryPerformanceMiddleware, slow_query_threshold=2.0)

# Note: Caching and Compression middleware disabled due to Content-Length conflicts with Swagger docs
# TODO: Fix middleware to work properly with streaming responses
# app.add_middleware(CacheMiddleware, cache_ttl=300)
# app.add_middleware(CompressionMiddleware)

# Include routers
app.include_router(health.router, prefix="/api/v1", tags=["Health"])
app.include_router(device_events.router, prefix="/api/v1", tags=["Device Events"])
app.include_router(analytics.router, prefix="/api/v1", tags=["Analytics"])
app.include_router(drug_safety.router, prefix="/api/v1", tags=["Drug Safety (FAERS)"])


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "FDA Report Service API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler"""
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc),
            "path": str(request.url),
        },
    )
