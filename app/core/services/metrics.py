import time
import logging
from typing import Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import asyncio

logger = logging.getLogger(__name__)

@dataclass
class PerformanceMetrics:
    """Simple performance metrics collector"""
    summary_requests_total: int = 0
    summary_requests_success: int = 0
    summary_requests_failed: int = 0
    summary_duration_total: float = 0.0
    summary_duration_count: int = 0
    queue_depth_current: int = 0
    queue_depth_max: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    workers_active: int = 0
    last_reset: datetime = field(default_factory=datetime.utcnow)
    
    def get_average_duration(self) -> float:
        """Get average summary generation duration"""
        if self.summary_duration_count == 0:
            return 0.0
        return self.summary_duration_total / self.summary_duration_count
    
    def get_success_rate(self) -> float:
        """Get success rate as percentage"""
        if self.summary_requests_total == 0:
            return 100.0
        return (self.summary_requests_success / self.summary_requests_total) * 100
    
    def reset(self):
        """Reset counters for next period"""
        self.summary_requests_total = 0
        self.summary_requests_success = 0
        self.summary_requests_failed = 0
        self.summary_duration_total = 0.0
        self.summary_duration_count = 0
        self.queue_depth_max = 0
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_reset = datetime.utcnow()

class MetricsCollector:
    """Simple metrics collector for summary system performance"""
    
    def __init__(self, log_interval_seconds: int = 300):  # 5 minutes
        self.metrics = PerformanceMetrics()
        self.log_interval = log_interval_seconds
        self._logging_task = None
        self._is_running = False
    
    async def start(self):
        """Start periodic metrics logging"""
        if self._is_running:
            return
        
        self._is_running = True
        self._logging_task = asyncio.create_task(self._log_metrics_periodically())
        logger.info(f"Metrics collector started with {self.log_interval}s intervals")
    
    async def stop(self):
        """Stop metrics logging"""
        if not self._is_running:
            return
        
        self._is_running = False
        if self._logging_task:
            self._logging_task.cancel()
            try:
                await self._logging_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Metrics collector stopped")
    
    def record_summary_request(self):
        """Record a summary request started"""
        self.metrics.summary_requests_total += 1
    
    def record_summary_success(self, duration_seconds: float):
        """Record a successful summary generation"""
        self.metrics.summary_requests_success += 1
        self.metrics.summary_duration_total += duration_seconds
        self.metrics.summary_duration_count += 1
    
    def record_summary_failure(self):
        """Record a failed summary generation"""
        self.metrics.summary_requests_failed += 1
    
    def record_queue_depth(self, depth: int):
        """Record current queue depth"""
        self.metrics.queue_depth_current = depth
        if depth > self.metrics.queue_depth_max:
            self.metrics.queue_depth_max = depth
    
    def record_cache_hit(self):
        """Record a cache hit"""
        self.metrics.cache_hits += 1
    
    def record_cache_miss(self):
        """Record a cache miss"""
        self.metrics.cache_misses += 1
    
    def set_workers_active(self, count: int):
        """Set number of active workers"""
        self.metrics.workers_active = count
    
    def get_metrics_dict(self) -> Dict:
        """Get current metrics as dictionary"""
        return {
            "summary_requests_total": self.metrics.summary_requests_total,
            "summary_requests_success": self.metrics.summary_requests_success,
            "summary_requests_failed": self.metrics.summary_requests_failed,
            "summary_avg_duration_seconds": self.metrics.get_average_duration(),
            "summary_success_rate_percent": self.metrics.get_success_rate(),
            "queue_depth_current": self.metrics.queue_depth_current,
            "queue_depth_max": self.metrics.queue_depth_max,
            "cache_hits": self.metrics.cache_hits,
            "cache_misses": self.metrics.cache_misses,
            "cache_hit_rate_percent": self._get_cache_hit_rate(),
            "workers_active": self.metrics.workers_active,
            "uptime_minutes": self._get_uptime_minutes()
        }
    
    def _get_cache_hit_rate(self) -> float:
        """Calculate cache hit rate"""
        total_cache_requests = self.metrics.cache_hits + self.metrics.cache_misses
        if total_cache_requests == 0:
            return 0.0
        return (self.metrics.cache_hits / total_cache_requests) * 100
    
    def _get_uptime_minutes(self) -> float:
        """Get uptime since last reset in minutes"""
        uptime = datetime.utcnow() - self.metrics.last_reset
        return uptime.total_seconds() / 60
    
    async def _log_metrics_periodically(self):
        """Periodically log performance metrics"""
        while self._is_running:
            try:
                await asyncio.sleep(self.log_interval)
                
                metrics = self.get_metrics_dict()
                
                logger.info(
                    f"PERFORMANCE METRICS - "
                    f"Requests: {metrics['summary_requests_total']} "
                    f"(Success: {metrics['summary_success_rate_percent']:.1f}%) | "
                    f"Avg Duration: {metrics['summary_avg_duration_seconds']:.2f}s | "
                    f"Queue: {metrics['queue_depth_current']} (Max: {metrics['queue_depth_max']}) | "
                    f"Cache Hit Rate: {metrics['cache_hit_rate_percent']:.1f}% | "
                    f"Workers: {metrics['workers_active']} | "
                    f"Uptime: {metrics['uptime_minutes']:.1f}m"
                )
                
                # Reset metrics for next period
                self.metrics.reset()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in metrics logging: {e}")
                await asyncio.sleep(10)

class MetricsTimer:
    """Context manager for timing operations"""
    
    def __init__(self, metrics_collector: MetricsCollector, operation_name: str):
        self.metrics = metrics_collector
        self.operation = operation_name
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            duration = time.time() - self.start_time
            
            if exc_type is None:
                # Success
                if self.operation == "summary":
                    self.metrics.record_summary_success(duration)
            else:
                # Failure
                if self.operation == "summary":
                    self.metrics.record_summary_failure()

# Global metrics collector
metrics_collector = MetricsCollector()