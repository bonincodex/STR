"""
STR Investment System - Celery Configuration
Background task processing for async operations.
"""

import os
from celery import Celery
from celery.schedules import crontab

# Initialize Celery
celery = Celery(
    'str_tasks',
    broker=os.getenv('REDIS_URL', 'redis://localhost:6379/0'),
    backend=os.getenv('REDIS_URL', 'redis://localhost:6379/0'),
    include=['tasks']
)

# Celery Configuration
celery.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='America/Los_Angeles',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    worker_prefetch_multiplier=1,
    worker_concurrency=4,
)

# Scheduled Tasks
celery.conf.beat_schedule = {
    # Daily database backup
    'daily-backup': {
        'task': 'tasks.create_backup',
        'schedule': crontab(hour=2, minute=0),  # 2 AM daily
    },
    # Hourly market data sync
    'hourly-market-sync': {
        'task': 'tasks.sync_market_data',
        'schedule': crontab(minute=0),  # Every hour
    },
    # Daily price alerts check
    'daily-price-alerts': {
        'task': 'tasks.check_price_alerts',
        'schedule': crontab(hour=8, minute=0),  # 8 AM daily
    },
    # Weekly analytics report
    'weekly-analytics': {
        'task': 'tasks.generate_weekly_report',
        'schedule': crontab(hour=9, minute=0, day_of_week=1),  # Monday 9 AM
    },
}


# Initialize Flask app context for tasks
def make_celery(app):
    """Create Celery instance integrated with Flask"""
    celery.conf.update(app.config)
    
    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    
    celery.Task = ContextTask
    return celery
