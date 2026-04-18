import logging
from typing import Optional, Dict, Tuple
from datetime import datetime, timedelta
import asyncio
import hashlib
from app.core.services.metrics import metrics_collector

logger = logging.getLogger(__name__)

class SummaryCache:
    """In-memory cache for conversation summaries to reduce database queries"""
    
    def __init__(self, ttl_seconds: int = 300, max_size: int = 1000):
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self.cache: Dict[str, Tuple[str, datetime]] = {}
        self._cleanup_task = None
        self._is_running = False
    
    async def start(self):
        """Start the cache cleanup task"""
        if self._is_running:
            return
        
        self._is_running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_expired())
        logger.info(f"Summary cache started with TTL {self.ttl_seconds}s, max_size {self.max_size}")
    
    async def stop(self):
        """Stop the cache cleanup task"""
        if not self._is_running:
            return
        
        self._is_running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Summary cache stopped")
    
    def get(self, thread_id: str, chat_type: str) -> Optional[str]:
        """Get cached summary if not expired"""
        cache_key = self._make_key(thread_id, chat_type)
        
        if cache_key in self.cache:
            summary, timestamp = self.cache[cache_key]
            
            # Check if expired
            if datetime.utcnow() - timestamp < timedelta(seconds=self.ttl_seconds):
                logger.debug(f"Cache hit for {cache_key}")
                metrics_collector.record_cache_hit()
                return summary
            else:
                # Remove expired entry
                del self.cache[cache_key]
                logger.debug(f"Cache expired for {cache_key}")
        
        logger.debug(f"Cache miss for {cache_key}")
        metrics_collector.record_cache_miss()
        return None
    
    def set(self, thread_id: str, chat_type: str, summary: str):
        """Cache a summary with current timestamp"""
        cache_key = self._make_key(thread_id, chat_type)
        
        # Implement LRU eviction if cache is full
        if len(self.cache) >= self.max_size:
            self._evict_oldest()
        
        self.cache[cache_key] = (summary, datetime.utcnow())
        logger.debug(f"Cached summary for {cache_key} ({len(summary)} chars)")
    
    def invalidate(self, thread_id: str, chat_type: str):
        """Remove a specific entry from cache"""
        cache_key = self._make_key(thread_id, chat_type)
        if cache_key in self.cache:
            del self.cache[cache_key]
            logger.debug(f"Invalidated cache for {cache_key}")
    
    def clear(self):
        """Clear all cached entries"""
        count = len(self.cache)
        self.cache.clear()
        logger.info(f"Cleared {count} cached summaries")
    
    def get_stats(self) -> Dict[str, int]:
        """Get cache statistics"""
        return {
            "total_entries": len(self.cache),
            "max_size": self.max_size,
            "ttl_seconds": self.ttl_seconds
        }
    
    def _make_key(self, thread_id: str, chat_type: str) -> str:
        """Generate cache key from thread_id and chat_type"""
        key_string = f"{chat_type}:{thread_id}"
        return hashlib.md5(key_string.encode()).hexdigest()[:16]
    
    def _evict_oldest(self):
        """Remove oldest entry when cache is full"""
        if not self.cache:
            return
        
        # Find oldest entry by timestamp
        oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][1])
        del self.cache[oldest_key]
        logger.debug(f"Evicted oldest cache entry: {oldest_key}")
    
    async def _cleanup_expired(self):
        """Periodically remove expired entries"""
        while self._is_running:
            try:
                await asyncio.sleep(60)  # Run every minute
                
                current_time = datetime.utcnow()
                expired_keys = []
                
                for cache_key, (summary, timestamp) in self.cache.items():
                    if current_time - timestamp >= timedelta(seconds=self.ttl_seconds):
                        expired_keys.append(cache_key)
                
                for key in expired_keys:
                    del self.cache[key]
                
                if expired_keys:
                    logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cache cleanup: {e}")
                await asyncio.sleep(10)

# Global cache instance
summary_cache = SummaryCache()