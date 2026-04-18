import asyncio
import logging
from typing import Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from app.database.session import get_db
from app.core.services.summary_service import SummaryService
from app.core.services.metrics import metrics_collector, MetricsTimer

logger = logging.getLogger(__name__)

@dataclass
class SummaryUpdateRequest:
    thread_id: str
    chat_type: str
    priority: int = 1  # Higher priority for active conversations
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()

class SummaryQueue:
    def __init__(self, num_workers: int = 5, batch_size: int = 3):
        self.queue = asyncio.Queue()
        self.pending_updates = set()  # Track pending thread_ids to avoid duplicates
        self.is_running = False
        self.num_workers = num_workers
        self.batch_size = batch_size
        self.worker_tasks = []
        self.last_update_times = {}  # Track last update time per thread
        self.min_update_interval = timedelta(seconds=30)  # Minimum time between updates
        self._cleanup_task = None
        
    async def start(self):
        """Start the summary queue workers"""
        if self.is_running:
            logger.warning("Summary queue workers are already running")
            return
            
        self.is_running = True
        
        # Start multiple worker tasks
        for i in range(self.num_workers):
            worker_task = asyncio.create_task(self._worker(f"worker-{i}"))
            self.worker_tasks.append(worker_task)
        
        # Start cleanup task
        self._cleanup_task = asyncio.create_task(self._cleanup_old_entries())
        
        # Update metrics
        metrics_collector.set_workers_active(self.num_workers)
        
        logger.info(f"Started {self.num_workers} summary queue workers with batch size {self.batch_size}")
        
    async def stop(self):
        """Stop all summary queue workers"""
        if not self.is_running:
            return
            
        self.is_running = False
        
        # Cancel all worker tasks
        for task in self.worker_tasks:
            task.cancel()
        
        # Cancel cleanup task
        if self._cleanup_task:
            self._cleanup_task.cancel()
        
        # Wait for all tasks to complete
        tasks_to_wait = self.worker_tasks + ([self._cleanup_task] if self._cleanup_task else [])
        if tasks_to_wait:
            try:
                await asyncio.gather(*tasks_to_wait, return_exceptions=True)
            except Exception as e:
                logger.debug(f"Exception during worker shutdown: {e}")
        
        self.worker_tasks.clear()
        self._cleanup_task = None
        logger.info(f"Stopped {self.num_workers} summary queue workers")
        
    async def add_update_request(self, thread_id: str, chat_type: str, priority: int = 1):
        """Add a summary update request to the queue"""
        # Avoid duplicate requests
        if thread_id in self.pending_updates:
            logger.debug(f"Update request for thread {thread_id} already pending")
            return
            
        # Rate limiting per thread
        last_update = self.last_update_times.get(thread_id)
        if last_update:
            time_since_update = datetime.utcnow() - last_update
            if time_since_update < self.min_update_interval:
                logger.debug(f"Skipping update for thread {thread_id}, last updated {time_since_update.seconds}s ago")
                return
        
        request = SummaryUpdateRequest(
            thread_id=thread_id,
            chat_type=chat_type,
            priority=priority
        )
        
        self.pending_updates.add(thread_id)
        await self.queue.put(request)
        
        # Update queue depth metric
        metrics_collector.record_queue_depth(self.queue.qsize())
        
        logger.debug(f"Added summary update request for thread {thread_id}")
        
    async def _worker(self, worker_id: str):
        """Background worker to process summary update requests with batch processing"""
        logger.info(f"Summary queue worker {worker_id} started")
        
        while self.is_running:
            try:
                # Collect a batch of requests
                batch = await self._collect_batch()
                
                if not batch:
                    await asyncio.sleep(0.1)  # Brief pause if no requests
                    continue
                
                # Process batch concurrently
                await self._process_batch(batch, worker_id)
                
            except asyncio.CancelledError:
                logger.info(f"Summary queue worker {worker_id} cancelled")
                break
            except Exception as e:
                logger.error(f"Error in summary queue worker {worker_id}: {str(e)}")
                await asyncio.sleep(5)  # Brief pause on error
                
        logger.info(f"Summary queue worker {worker_id} stopped")
    
    async def _collect_batch(self) -> list[SummaryUpdateRequest]:
        """Collect a batch of requests from the queue"""
        batch = []
        
        try:
            # Get first request (blocking)
            first_request = await asyncio.wait_for(self.queue.get(), timeout=1.0)
            batch.append(first_request)
            
            # Try to get additional requests for batch (non-blocking)
            for _ in range(self.batch_size - 1):
                try:
                    request = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                    batch.append(request)
                except asyncio.TimeoutError:
                    break  # No more requests available
                    
        except asyncio.TimeoutError:
            pass  # No requests available
        
        return batch
    
    async def _process_batch(self, batch: list[SummaryUpdateRequest], worker_id: str):
        """Process a batch of summary requests concurrently"""
        if not batch:
            return
        
        logger.debug(f"Worker {worker_id} processing batch of {len(batch)} requests")
        
        # Remove all from pending set
        for request in batch:
            self.pending_updates.discard(request.thread_id)
        
        # Process all requests concurrently
        tasks = [self._process_update(request) for request in batch]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Update last update times for successful requests
        for i, (request, result) in enumerate(zip(batch, results)):
            if not isinstance(result, Exception):
                self.last_update_times[request.thread_id] = datetime.utcnow()
            else:
                logger.error(f"Error processing request for thread {request.thread_id}: {result}")
        
        logger.debug(f"Worker {worker_id} completed batch of {len(batch)} requests")
                
    async def _process_update(self, request: SummaryUpdateRequest):
        """Process a single summary update request"""
        db = None
        try:
            metrics_collector.record_summary_request()
            
            db = next(get_db())
            summary_service = SummaryService(db)
            
            # Check if update is still needed
            if not summary_service.should_update_summary(request.thread_id, request.chat_type):
                logger.debug(f"Summary update not needed for thread {request.thread_id}")
                return
                
            logger.info(f"Processing summary update for thread {request.thread_id}")
            
            # Use metrics timer to track duration
            with MetricsTimer(metrics_collector, "summary"):
                await summary_service.update_conversation_summary(
                    request.thread_id, 
                    request.chat_type
                )
            
        except Exception as e:
            logger.error(f"Error updating summary for thread {request.thread_id}: {str(e)}")
            metrics_collector.record_summary_failure()
        finally:
            if db:
                db.close()

    async def _cleanup_old_entries(self):
        """Periodically clean up old entries to prevent memory growth"""
        logger.info("Memory cleanup task started")
        
        while self.is_running:
            try:
                await asyncio.sleep(300)  # Run every 5 minutes
                
                cutoff_time = datetime.utcnow() - timedelta(hours=1)
                
                # Clean old update times
                old_threads = [
                    thread_id for thread_id, update_time in self.last_update_times.items()
                    if update_time < cutoff_time
                ]
                
                for thread_id in old_threads:
                    del self.last_update_times[thread_id]
                
                if old_threads:
                    logger.info(f"Cleaned up {len(old_threads)} old thread entries from memory")
                    
            except asyncio.CancelledError:
                logger.info("Memory cleanup task cancelled")
                break
            except Exception as e:
                logger.error(f"Error in memory cleanup task: {str(e)}")
                await asyncio.sleep(60)  # Wait a minute before retrying

# Global instance
summary_queue = SummaryQueue()