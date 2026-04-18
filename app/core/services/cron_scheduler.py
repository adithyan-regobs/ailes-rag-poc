import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any
from app.database.session import get_db
from app.core.services.user_sync_service import user_sync_service
import os

logger = logging.getLogger(__name__)

class CronScheduler:
    def __init__(self):
        self.is_running = False
        self.sync_task = None
        self.sync_interval = int(os.getenv("USER_SYNC_INTERVAL", "300"))  # Default: 5 minutes (300 seconds)
        self.last_sync_time = None
        self.sync_enabled = os.getenv("USER_SYNC_ENABLED", "true").lower() == "true"
        self.max_retries = 3
        self.retry_delay = 30  # seconds between retries
        
    async def start(self):
        """Start the CRON scheduler"""
        if not self.sync_enabled:
            logger.info("User sync is disabled via environment variable")
            return
            
        if self.is_running:
            logger.warning("CRON scheduler is already running")
            return
            
        self.is_running = True
        self.sync_task = asyncio.create_task(self._scheduler_loop())
        logger.info(f"CRON scheduler started with interval: {self.sync_interval} seconds")
        
    async def stop(self):
        """Stop the CRON scheduler"""
        if not self.is_running:
            return
            
        self.is_running = False
        if self.sync_task:
            self.sync_task.cancel()
            try:
                await self.sync_task
            except asyncio.CancelledError:
                pass
        logger.info("CRON scheduler stopped")
        
    async def _scheduler_loop(self):
        """Main scheduler loop that runs the sync at regular intervals"""
        logger.info(f"CRON scheduler loop started - will sync every {self.sync_interval} seconds ({self.sync_interval/60:.1f} minutes)")
        
        # Run initial sync after a short delay
        await asyncio.sleep(30)  # 30 second delay on startup to let app initialize
        
        while self.is_running:
            try:
                # Run the sync with retry logic
                await self._run_sync_job_with_retry()
                
                # Wait for next interval
                logger.info(f"Next sync scheduled in {self.sync_interval} seconds ({self.sync_interval/60:.1f} minutes)")
                await asyncio.sleep(self.sync_interval)
                
            except asyncio.CancelledError:
                logger.info("CRON scheduler loop cancelled")
                break
            except Exception as e:
                logger.error(f"Unexpected error in CRON scheduler loop: {str(e)}")
                # Wait before retrying the entire loop
                await asyncio.sleep(self.retry_delay)
                
    async def _run_sync_job(self):
        """Run the user synchronization job"""
        logger.info("Starting scheduled user sync job")
        start_time = datetime.now()
        
        db = None
        try:
            # Get database session
            db = next(get_db())
            
            # Run the sync
            result = await user_sync_service.run_sync(db)
            
            # Update last sync time
            self.last_sync_time = datetime.now()
            
            # Log results
            if result.get('success'):
                stats = result.get('stats', {})
                logger.info(f"Sync completed successfully in {stats.get('sync_duration', 0):.2f} seconds")
                logger.info(f"Sync stats: Created={stats.get('created_users', 0)}, "
                          f"Updated={stats.get('updated_users', 0)}, "
                          f"Deleted={stats.get('deleted_users', 0)}, "
                          f"Errors={stats.get('errors', 0)}")
            else:
                logger.error(f"Sync failed: {result.get('error')}")
                raise Exception(result.get('error'))
                
        except Exception as e:
            logger.error(f"Critical error in sync job: {str(e)}")
            raise
            
        finally:
            if db:
                db.close()
            duration = (datetime.now() - start_time).total_seconds()
            logger.info(f"Sync job completed in {duration:.2f} seconds")
    
    async def _run_sync_job_with_retry(self):
        """Run sync job with retry logic"""
        for attempt in range(self.max_retries):
            try:
                logger.info(f"Sync attempt {attempt + 1}/{self.max_retries}")
                await self._run_sync_job()
                # Success - break out of retry loop
                return
                
            except Exception as e:
                logger.error(f"Sync attempt {attempt + 1} failed: {str(e)}")
                
                if attempt < self.max_retries - 1:
                    # Not the last attempt - wait before retrying
                    logger.info(f"Retrying in {self.retry_delay} seconds...")
                    await asyncio.sleep(self.retry_delay)
                else:
                    # Last attempt failed
                    logger.error(f"All {self.max_retries} sync attempts failed. Will retry in next scheduled interval.")
            
    async def run_manual_sync(self) -> Dict[str, Any]:
        """Run a manual sync (for API endpoints)"""
        logger.info("Running manual user sync")
        
        db = None
        try:
            db = next(get_db())
            result = await user_sync_service.run_sync(db)
            self.last_sync_time = datetime.now()
            return result
                
        except Exception as e:
            logger.error(f"Manual sync failed: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }
        finally:
            if db:
                db.close()
            
    def get_status(self) -> Dict[str, Any]:
        """Get the current status of the CRON scheduler"""
        return {
            "is_running": self.is_running,
            "sync_enabled": self.sync_enabled,
            "sync_interval": self.sync_interval,
            "last_sync_time": self.last_sync_time.isoformat() if self.last_sync_time else None,
            "next_sync_time": (self.last_sync_time + timedelta(seconds=self.sync_interval)).isoformat() if self.last_sync_time else None
        }

# Global instance
cron_scheduler = CronScheduler()