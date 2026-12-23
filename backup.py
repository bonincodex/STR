"""
STR Investment System - Database Backup Module
Automated backup functionality for SQLite and PostgreSQL databases.

Features:
- Automated scheduled backups
- Local and cloud storage options
- Backup rotation and cleanup
- Restore functionality
"""

import os
import sqlite3
import shutil
import gzip
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List

logger = logging.getLogger(__name__)


class DatabaseBackup:
    """Database backup and restore functionality"""
    
    def __init__(
        self,
        db_path: str,
        backup_dir: str = "backups",
        max_backups: int = 30,
        compress: bool = True
    ):
        self.db_path = db_path
        self.backup_dir = Path(backup_dir)
        self.max_backups = max_backups
        self.compress = compress
        
        # Ensure backup directory exists
        self.backup_dir.mkdir(parents=True, exist_ok=True)
    
    def create_backup(self, label: str = None) -> Optional[str]:
        """
        Create a backup of the database.
        
        Args:
            label: Optional label for the backup file
            
        Returns:
            Path to the backup file or None if failed
        """
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            label_str = f"_{label}" if label else ""
            
            # Determine backup filename
            db_name = Path(self.db_path).stem
            if self.compress:
                backup_filename = f"{db_name}_backup_{timestamp}{label_str}.db.gz"
            else:
                backup_filename = f"{db_name}_backup_{timestamp}{label_str}.db"
            
            backup_path = self.backup_dir / backup_filename
            
            # Create backup
            if self.compress:
                # Compressed backup
                with sqlite3.connect(self.db_path) as source:
                    with gzip.open(backup_path, 'wb') as f_out:
                        for line in source.iterdump():
                            f_out.write((line + '\n').encode('utf-8'))
            else:
                # Direct copy backup
                shutil.copy2(self.db_path, backup_path)
            
            logger.info(f"Database backup created: {backup_path}")
            
            # Cleanup old backups
            self._cleanup_old_backups()
            
            return str(backup_path)
            
        except Exception as e:
            logger.error(f"Backup failed: {e}")
            return None
    
    def restore_backup(self, backup_path: str) -> bool:
        """
        Restore database from a backup file.
        
        Args:
            backup_path: Path to the backup file
            
        Returns:
            True if successful, False otherwise
        """
        try:
            backup_file = Path(backup_path)
            
            if not backup_file.exists():
                logger.error(f"Backup file not found: {backup_path}")
                return False
            
            # Create a backup of current database before restoring
            self.create_backup(label="pre_restore")
            
            if str(backup_path).endswith('.gz'):
                # Restore from compressed backup
                with gzip.open(backup_path, 'rb') as f_in:
                    sql_script = f_in.read().decode('utf-8')
                
                # Delete existing database and recreate
                if os.path.exists(self.db_path):
                    os.remove(self.db_path)
                
                with sqlite3.connect(self.db_path) as conn:
                    conn.executescript(sql_script)
            else:
                # Restore from direct copy
                shutil.copy2(backup_path, self.db_path)
            
            logger.info(f"Database restored from: {backup_path}")
            return True
            
        except Exception as e:
            logger.error(f"Restore failed: {e}")
            return False
    
    def list_backups(self) -> List[dict]:
        """List all available backups"""
        backups = []
        
        for backup_file in self.backup_dir.glob("*.db*"):
            stat = backup_file.stat()
            backups.append({
                'filename': backup_file.name,
                'path': str(backup_file),
                'size_bytes': stat.st_size,
                'size_mb': round(stat.st_size / (1024 * 1024), 2),
                'created': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                'compressed': backup_file.suffix == '.gz'
            })
        
        # Sort by creation time (newest first)
        backups.sort(key=lambda x: x['created'], reverse=True)
        return backups
    
    def _cleanup_old_backups(self):
        """Remove old backups exceeding max_backups limit"""
        backups = self.list_backups()
        
        if len(backups) > self.max_backups:
            # Delete oldest backups
            for backup in backups[self.max_backups:]:
                try:
                    os.remove(backup['path'])
                    logger.info(f"Removed old backup: {backup['filename']}")
                except Exception as e:
                    logger.error(f"Failed to remove old backup: {e}")
    
    def get_backup_stats(self) -> dict:
        """Get backup statistics"""
        backups = self.list_backups()
        
        if not backups:
            return {
                'total_backups': 0,
                'total_size_mb': 0,
                'oldest_backup': None,
                'newest_backup': None
            }
        
        total_size = sum(b['size_bytes'] for b in backups)
        
        return {
            'total_backups': len(backups),
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'oldest_backup': backups[-1]['created'] if backups else None,
            'newest_backup': backups[0]['created'] if backups else None
        }


class BackupScheduler:
    """Scheduled backup management"""
    
    def __init__(self, backup_manager: DatabaseBackup):
        self.backup_manager = backup_manager
        self._scheduler = None
    
    def start_scheduled_backups(self, interval_hours: int = 24):
        """Start scheduled automatic backups"""
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            
            self._scheduler = BackgroundScheduler()
            self._scheduler.add_job(
                self.backup_manager.create_backup,
                trigger='interval',
                hours=interval_hours,
                id='database_backup',
                kwargs={'label': 'scheduled'}
            )
            self._scheduler.start()
            logger.info(f"Backup scheduler started (every {interval_hours} hours)")
            
        except ImportError:
            logger.warning("APScheduler not installed. Scheduled backups disabled.")
    
    def stop_scheduled_backups(self):
        """Stop scheduled backups"""
        if self._scheduler:
            self._scheduler.shutdown()
            logger.info("Backup scheduler stopped")


# Convenience function for quick backups
def quick_backup(db_path: str = None, label: str = None) -> Optional[str]:
    """Create a quick backup with default settings"""
    db_path = db_path or os.getenv('DATABASE_PATH', 'data/str_data.db')
    backup = DatabaseBackup(db_path)
    return backup.create_backup(label)


# Initialize backup for the main database
def init_backup_system(app):
    """Initialize automated backup system for Flask app"""
    db_path = getattr(app, 'config', {}).get('DATABASE_PATH', 'data/str_data.db')
    
    backup_manager = DatabaseBackup(
        db_path=db_path,
        backup_dir='backups',
        max_backups=30,
        compress=True
    )
    
    scheduler = BackupScheduler(backup_manager)
    
    # Create initial backup
    backup_manager.create_backup(label='startup')
    
    # Start daily backups
    scheduler.start_scheduled_backups(interval_hours=24)
    
    # Store in app context
    app.backup_manager = backup_manager
    app.backup_scheduler = scheduler
    
    return backup_manager
