"""API middleware for logging, metrics, and performance monitoring."""

import time
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

logger = structlog.get_logger()


class QueryPerformanceMiddleware(BaseHTTPMiddleware):
    """Log query performance and slow queries."""
    
    def __init__(self, app, slow_query_threshold: float = 1.0):
        super().__init__(app)
        self.slow_query_threshold = slow_query_threshold
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Track request timing and log slow queries."""
        start_time = time.time()
        
        # Process request
        response = await call_next(request)
        
        # Calculate duration
        duration = time.time() - start_time
        
        # Log request
        log_data = {
            "method": request.method,
            "path": request.url.path,
            "query_params": dict(request.query_params),
            "status_code": response.status_code,
            "duration_seconds": round(duration, 3),
        }
        
        # Flag slow queries
        if duration > self.slow_query_threshold:
            logger.warning("slow_query_detected", **log_data, threshold=self.slow_query_threshold)
        else:
            logger.info("request_completed", **log_data)
        
        # Add performance headers
        response.headers["X-Response-Time"] = f"{duration:.3f}s"
        
        return response


class CacheMiddleware(BaseHTTPMiddleware):
    """Simple in-memory cache for GET requests."""
    
    def __init__(self, app, cache_ttl: int = 300):
        super().__init__(app)
        self.cache = {}
        self.cache_ttl = cache_ttl
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Cache GET requests with query params."""
        # Only cache GET requests
        if request.method != "GET":
            return await call_next(request)
        
        # Check if caching is disabled via query param
        if request.query_params.get("use_cache") == "false":
            return await call_next(request)
        
        # Build cache key
        cache_key = f"{request.url.path}?{request.url.query}"
        
        # Check cache
        if cache_key in self.cache:
            cached_response, cached_time = self.cache[cache_key]
            age = time.time() - cached_time
            
            if age < self.cache_ttl:
                logger.debug("cache_hit", path=request.url.path, age_seconds=round(age, 1))
                # Clone response with cache headers
                cached_response.headers["X-Cache"] = "HIT"
                cached_response.headers["X-Cache-Age"] = f"{age:.1f}s"
                return cached_response
            else:
                # Expired
                del self.cache[cache_key]
        
        # Cache miss - process request
        response = await call_next(request)
        
        # Cache successful GET responses
        if response.status_code == 200 and request.method == "GET":
            self.cache[cache_key] = (response, time.time())
            response.headers["X-Cache"] = "MISS"
            logger.debug("cache_miss", path=request.url.path)
        
        return response
    
    def clear_cache(self):
        """Clear all cached responses."""
        self.cache.clear()
        logger.info("cache_cleared", cached_entries=len(self.cache))


class CompressionMiddleware(BaseHTTPMiddleware):
    """Add compression hints for large responses."""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Add compression headers."""
        response = await call_next(request)
        
        # Suggest compression for large responses
        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > 1024:  # > 1KB
            response.headers["Vary"] = "Accept-Encoding"
        
        return response
