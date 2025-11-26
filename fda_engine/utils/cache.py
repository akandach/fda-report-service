"""
Simple query result caching for development
Uses local file-based cache. For production, use Redis.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional
import structlog

logger = structlog.get_logger()


class QueryCache:
    """Simple file-based query cache for development"""
    
    def __init__(self, cache_dir: Path = Path("data/cache/queries"), ttl_seconds: int = 3600):
        """
        Initialize cache
        
        Args:
            cache_dir: Directory for cache files
            ttl_seconds: Time-to-live in seconds (default: 1 hour)
        """
        self.cache_dir = cache_dir
        self.ttl_seconds = ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger.bind(cache_dir=str(cache_dir))
    
    def _get_cache_key(self, query: str, params: dict) -> str:
        """Generate cache key from query and parameters"""
        # Create a unique key from query + params
        key_str = f"{query}:{json.dumps(params, sort_keys=True)}"
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, query: str, params: dict = None) -> Optional[Any]:
        """
        Get cached query result
        
        Args:
            query: SQL query
            params: Query parameters
            
        Returns:
            Cached result or None if not found/expired
        """
        params = params or {}
        cache_key = self._get_cache_key(query, params)
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        if not cache_file.exists():
            self.logger.debug("cache_miss", key=cache_key)
            return None
        
        try:
            with open(cache_file, 'r') as f:
                cached_data = json.load(f)
            
            # Check TTL
            if time.time() - cached_data['timestamp'] > self.ttl_seconds:
                self.logger.debug("cache_expired", key=cache_key, age=time.time() - cached_data['timestamp'])
                cache_file.unlink()  # Delete expired cache
                return None
            
            self.logger.info("cache_hit", key=cache_key, age=time.time() - cached_data['timestamp'])
            return cached_data['result']
            
        except Exception as e:
            self.logger.error("cache_read_error", key=cache_key, error=str(e))
            return None
    
    def set(self, query: str, result: Any, params: dict = None) -> None:
        """
        Cache query result
        
        Args:
            query: SQL query
            result: Query result to cache
            params: Query parameters
        """
        params = params or {}
        cache_key = self._get_cache_key(query, params)
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        try:
            cached_data = {
                'query': query,
                'params': params,
                'result': result,
                'timestamp': time.time(),
            }
            
            with open(cache_file, 'w') as f:
                json.dump(cached_data, f)
            
            self.logger.info("cache_set", key=cache_key, result_size=len(str(result)))
            
        except Exception as e:
            self.logger.error("cache_write_error", key=cache_key, error=str(e))
    
    def clear(self) -> int:
        """Clear all cached queries"""
        count = 0
        for cache_file in self.cache_dir.glob("*.json"):
            cache_file.unlink()
            count += 1
        
        self.logger.info("cache_cleared", files_deleted=count)
        return count
    
    def clear_expired(self) -> int:
        """Clear expired cache entries"""
        count = 0
        for cache_file in self.cache_dir.glob("*.json"):
            try:
                with open(cache_file, 'r') as f:
                    cached_data = json.load(f)
                
                if time.time() - cached_data['timestamp'] > self.ttl_seconds:
                    cache_file.unlink()
                    count += 1
            except Exception:
                pass
        
        self.logger.info("expired_cache_cleared", files_deleted=count)
        return count


# For production, use Redis cache
class RedisQueryCache:
    """Redis-based query cache for production"""
    
    def __init__(self, redis_url: str = "redis://localhost:6379", ttl_seconds: int = 3600):
        """
        Initialize Redis cache
        
        Args:
            redis_url: Redis connection URL
            ttl_seconds: Time-to-live in seconds
        """
        try:
            import redis
            self.redis_client = redis.from_url(redis_url)
            self.ttl_seconds = ttl_seconds
            self.logger = logger.bind(cache_type="redis")
            self.logger.info("redis_cache_initialized")
        except ImportError:
            raise ImportError("redis package required. Install with: pip install redis")
    
    def _get_cache_key(self, query: str, params: dict) -> str:
        """Generate cache key"""
        key_str = f"query:{query}:{json.dumps(params, sort_keys=True)}"
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, query: str, params: dict = None) -> Optional[Any]:
        """Get cached result"""
        params = params or {}
        cache_key = self._get_cache_key(query, params)
        
        try:
            cached = self.redis_client.get(cache_key)
            if cached:
                self.logger.info("cache_hit", key=cache_key)
                return json.loads(cached)
            else:
                self.logger.debug("cache_miss", key=cache_key)
                return None
        except Exception as e:
            self.logger.error("cache_error", error=str(e))
            return None
    
    def set(self, query: str, result: Any, params: dict = None) -> None:
        """Cache result"""
        params = params or {}
        cache_key = self._get_cache_key(query, params)
        
        try:
            self.redis_client.setex(
                cache_key,
                self.ttl_seconds,
                json.dumps(result)
            )
            self.logger.info("cache_set", key=cache_key)
        except Exception as e:
            self.logger.error("cache_error", error=str(e))
    
    def clear(self) -> int:
        """Clear all query cache keys"""
        # This would need pattern matching - implementation depends on Redis version
        self.logger.warning("clear_all_not_implemented")
        return 0
