"""
Redis Cache Layer
Caching strategies cho các queries và data access patterns
"""

import json
import pickle
from typing import Any, Optional, Callable, Dict, List
from functools import wraps
import hashlib
import logging
from datetime import timedelta

from database.connection import db_manager
from database.config import DatabaseConfig

logger = logging.getLogger(__name__)


class RedisCache:
    # Redis cache wrapper với các utility methods
    
    def __init__(self):
        self.config = DatabaseConfig()
        self._redis = None
    
    @property
    def redis(self):
        # Lazy load Redis client
        if self._redis is None:
            self._redis = db_manager.get_redis()
        return self._redis
    
    
    def get(self, key: str) -> Optional[Any]:
        # Get value from cache
        try:
            value = self.redis.get(key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.error(f"Redis get error for key '{key}': {e}")
            return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        # Set value in cache with optional TTL
        try:
            serialized = json.dumps(value, ensure_ascii=False)
            if ttl:
                return self.redis.setex(key, ttl, serialized)
            return self.redis.set(key, serialized)
        except Exception as e:
            logger.error(f"Redis set error for key '{key}': {e}")
            return False
    
    def delete(self, key: str) -> bool:
        # Delete key from cache
        try:
            return self.redis.delete(key) > 0
        except Exception as e:
            logger.error(f"Redis delete error for key '{key}': {e}")
            return False
    
    def exists(self, key: str) -> bool:
        # Check if key exists
        try:
            return self.redis.exists(key) > 0
        except Exception as e:
            logger.error(f"Redis exists error for key '{key}': {e}")
            return False
    
    def expire(self, key: str, ttl: int) -> bool:
        # Set expiration on key
        try:
            return self.redis.expire(key, ttl)
        except Exception as e:
            logger.error(f"Redis expire error for key '{key}': {e}")
            return False
    
    def ttl(self, key: str) -> int:
        # Get TTL
        try:
            return self.redis.ttl(key)
        except Exception as e:
            logger.error(f"Redis ttl error for key '{key}': {e}")
            return -1
    
    
    def delete_pattern(self, pattern: str) -> int:
        # Delete all keys matching pattern
        try:
            keys = self.redis.keys(pattern)
            if keys:
                return self.redis.delete(*keys)
            return 0
        except Exception as e:
            logger.error(f"Redis delete_pattern error for pattern '{pattern}': {e}")
            return 0
    
    def get_keys(self, pattern: str) -> List[str]:
        # Get all keys matching pattern
        try:
            return [k.decode() if isinstance(k, bytes) else k for k in self.redis.keys(pattern)]
        except Exception as e:
            logger.error(f"Redis get_keys error for pattern '{pattern}': {e}")
            return []
    
    # ==================== Hash Operations ====================
    
    def hget(self, name: str, key: str) -> Optional[Any]:
        # Get value from hash
        try:
            value = self.redis.hget(name, key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.error(f"Redis hget error for hash '{name}' key '{key}': {e}")
            return None
    
    def hset(self, name: str, key: str, value: Any) -> bool:
        # Set value in hash
        try:
            serialized = json.dumps(value, ensure_ascii=False)
            return self.redis.hset(name, key, serialized) >= 0
        except Exception as e:
            logger.error(f"Redis hset error for hash '{name}' key '{key}': {e}")
            return False
    
    def hgetall(self, name: str) -> Dict[str, Any]:
        # Get all values from hash
        try:
            data = self.redis.hgetall(name)
            return {k.decode() if isinstance(k, bytes) else k: json.loads(v) 
                    for k, v in data.items()}
        except Exception as e:
            logger.error(f"Redis hgetall error for hash '{name}': {e}")
            return {}
    
    def hdel(self, name: str, *keys: str) -> int:
        # Delete keys from hash
        try:
            return self.redis.hdel(name, *keys)
        except Exception as e:
            logger.error(f"Redis hdel error for hash '{name}': {e}")
            return 0
    
    def lpush(self, key: str, *values: Any) -> int:
        # Push values to head of list
        try:
            serialized = [json.dumps(v, ensure_ascii=False) for v in values]
            return self.redis.lpush(key, *serialized)
        except Exception as e:
            logger.error(f"Redis lpush error for key '{key}': {e}")
            return 0
    
    def rpush(self, key: str, *values: Any) -> int:
        # Push values to tail of list
        try:
            serialized = [json.dumps(v, ensure_ascii=False) for v in values]
            return self.redis.rpush(key, *serialized)
        except Exception as e:
            logger.error(f"Redis rpush error for key '{key}': {e}")
            return 0
    
    def lrange(self, key: str, start: int, end: int) -> List[Any]:
        # Get range from list
        try:
            values = self.redis.lrange(key, start, end)
            return [json.loads(v) for v in values]
        except Exception as e:
            logger.error(f"Redis lrange error for key '{key}': {e}")
            return []
    
    def sadd(self, key: str, *values: Any) -> int:
        # Add values to set
        try:
            serialized = [json.dumps(v, ensure_ascii=False) for v in values]
            return self.redis.sadd(key, *serialized)
        except Exception as e:
            logger.error(f"Redis sadd error for key '{key}': {e}")
            return 0
    
    def smembers(self, key: str) -> set:
        # Get all members of set
        try:
            values = self.redis.smembers(key)
            return {json.loads(v) for v in values}
        except Exception as e:
            logger.error(f"Redis smembers error for key '{key}': {e}")
            return set()
    
    def sismember(self, key: str, value: Any) -> bool:
        # Check if value is in set
        try:
            serialized = json.dumps(value, ensure_ascii=False)
            return self.redis.sismember(key, serialized)
        except Exception as e:
            logger.error(f"Redis sismember error for key '{key}': {e}")
            return False
    
    def incr(self, key: str, amount: int = 1) -> int:
        # Increment value
        try:
            return self.redis.incr(key, amount)
        except Exception as e:
            logger.error(f"Redis incr error for key '{key}': {e}")
            return 0
    
    def decr(self, key: str, amount: int = 1) -> int:
        # Decrement value
        try:
            return self.redis.decr(key, amount)
        except Exception as e:
            logger.error(f"Redis decr error for key '{key}': {e}")
            return 0


def generate_cache_key(prefix: str, *args, **kwargs) -> str:
    parts = [prefix]
    
    # Add positional args
    parts.extend(str(arg) for arg in args)
    
    # Add keyword args (sorted for consistency)
    if kwargs:
        sorted_kwargs = sorted(kwargs.items())
        kwargs_str = ':'.join(f"{k}={v}" for k, v in sorted_kwargs)
        # Hash if too long
        if len(kwargs_str) > 100:
            kwargs_hash = hashlib.md5(kwargs_str.encode()).hexdigest()[:8]
            parts.append(kwargs_hash)
        else:
            parts.extend(str(v) for k, v in sorted_kwargs)
    
    return ':'.join(parts)


def cached(
    prefix: str,
    ttl: Optional[int] = None,
    key_func: Optional[Callable] = None
):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            cache = RedisCache()
            
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = generate_cache_key(prefix, *args, **kwargs)
            
            # Try to get from cache
            cached_value = cache.get(cache_key)
            if cached_value is not None:
                logger.debug(f"Cache HIT: {cache_key}")
                return cached_value
            
            # Cache miss - execute function
            logger.debug(f"Cache MISS: {cache_key}")
            result = func(*args, **kwargs)
            
            # Store in cache
            cache_ttl = ttl or DatabaseConfig.CACHE_TTL_MEDIUM
            cache.set(cache_key, result, cache_ttl)
            
            return result
        
        return wrapper
    return decorator


def invalidate_cache(pattern: str):
    cache = RedisCache()
    deleted = cache.delete_pattern(pattern)
    logger.info(f"Invalidated {deleted} cache keys matching '{pattern}'")
    return deleted


# Global cache instance
cache = RedisCache()


class ProductCache:
    
    @staticmethod
    def get_product(product_id: str) -> Optional[Dict]:
  
        key = f"product:{product_id}"
        return cache.get(key)
    
    @staticmethod
    def set_product(product_id: str, data: Dict, ttl: int = DatabaseConfig.CACHE_TTL_LONG):
        key = f"product:{product_id}"
        return cache.set(key, data, ttl)
    
    @staticmethod
    def invalidate_product(product_id: str):
        key = f"product:{product_id}"
        return cache.delete(key)
    
    @staticmethod
    def invalidate_all_products():
        return invalidate_cache("product:*")


class SearchCache:
    
    @staticmethod
    def get_search_results(query: str, filters: Dict) -> Optional[List]:
        key = generate_cache_key('search', query=query, **filters)
        return cache.get(key)
    
    @staticmethod
    def set_search_results(query: str, filters: Dict, results: List, 
                          ttl: int = DatabaseConfig.CACHE_TTL_SHORT):
        key = generate_cache_key('search', query=query, **filters)
        return cache.set(key, results, ttl)
    
    @staticmethod
    def invalidate_all_searches():
        return invalidate_cache("search:*")


class SessionCache:
    
    @staticmethod
    def get_session(session_id: str) -> Optional[Dict]:
        key = f"session:{session_id}"
        return cache.get(key)
    
    @staticmethod
    def set_session(session_id: str, data: Dict, 
                   ttl: int = DatabaseConfig.CACHE_TTL_SESSION):
        key = f"session:{session_id}"
        return cache.set(key, data, ttl)
    
    @staticmethod
    def delete_session(session_id: str):
        key = f"session:{session_id}"
        return cache.delete(key)
