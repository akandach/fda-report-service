"""
FastAPI Server Entry Point
Run: uvicorn api_server:app --reload
Or: uv run uvicorn api_server:app --reload --host 0.0.0.0 --port 8000
"""

from fda_engine.api import app

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "api_server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
