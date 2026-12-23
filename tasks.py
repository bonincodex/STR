"""
STR Investment System - Celery Tasks
Background tasks for async processing.
"""

import os
import logging
from datetime import datetime, timedelta
from celery_app import celery

logger = logging.getLogger(__name__)


@celery.task(bind=True, name='tasks.create_backup')
def create_backup(self, label='scheduled'):
    """Create database backup"""
    from backup import DatabaseBackup
    
    try:
        backup = DatabaseBackup('data/str_data.db')
        result = backup.create_backup(label=label)
        
        if result:
            logger.info(f"Backup created: {result}")
            return {'success': True, 'path': result}
        else:
            return {'success': False, 'error': 'Backup failed'}
            
    except Exception as e:
        logger.error(f"Backup task error: {e}")
        self.retry(exc=e, countdown=60, max_retries=3)


@celery.task(bind=True, name='tasks.sync_market_data')
def sync_market_data(self):
    """Sync market data from external sources"""
    from integrations.market_data import MarketDataIntegration
    
    try:
        integration = MarketDataIntegration()
        
        # Get top markets to sync
        markets = [
            ('Austin', 'TX'),
            ('Nashville', 'TN'),
            ('Phoenix', 'AZ'),
            ('Tampa', 'FL'),
            ('Denver', 'CO'),
            ('Atlanta', 'GA'),
            ('San Diego', 'CA'),
            ('Las Vegas', 'NV'),
        ]
        
        results = []
        for city, state in markets:
            data = integration.fetch_market_data(city, state)
            if data:
                integration.store_market_data(city, state, data)
                results.append({'city': city, 'state': state, 'success': True})
            else:
                results.append({'city': city, 'state': state, 'success': False})
        
        return {'synced': len([r for r in results if r['success']]), 'results': results}
        
    except Exception as e:
        logger.error(f"Market sync error: {e}")
        return {'error': str(e)}


@celery.task(bind=True, name='tasks.check_price_alerts')
def check_price_alerts(self):
    """Check and send price alerts"""
    import sqlite3
    
    try:
        conn = sqlite3.connect('data/str_data.db')
        cursor = conn.cursor()
        
        # Check for price changes
        cursor.execute("""
            SELECT p.id, p.address, p.price, pa.target_price, u.email
            FROM properties p
            JOIN price_alerts pa ON p.id = pa.property_id
            JOIN users u ON pa.user_id = u.id
            WHERE pa.is_active = 1
            AND (
                (pa.alert_type = 'below' AND p.price <= pa.target_price)
                OR (pa.alert_type = 'above' AND p.price >= pa.target_price)
            )
        """)
        
        alerts = cursor.fetchall()
        conn.close()
        
        # Send notifications (would integrate with email/push)
        for alert in alerts:
            logger.info(f"Price alert triggered: {alert[1]} at ${alert[2]}")
        
        return {'alerts_triggered': len(alerts)}
        
    except Exception as e:
        logger.error(f"Alert check error: {e}")
        return {'error': str(e)}


@celery.task(bind=True, name='tasks.generate_weekly_report')
def generate_weekly_report(self):
    """Generate weekly analytics report"""
    import sqlite3
    import pandas as pd
    
    try:
        conn = sqlite3.connect('data/str_data.db')
        
        # Get weekly stats
        week_ago = (datetime.now() - timedelta(days=7)).isoformat()
        
        stats = {}
        
        # New properties this week
        df = pd.read_sql_query(f"""
            SELECT COUNT(*) as count FROM properties 
            WHERE created_at >= '{week_ago}'
        """, conn)
        stats['new_properties'] = df['count'].iloc[0] if not df.empty else 0
        
        # Analyses performed
        df = pd.read_sql_query(f"""
            SELECT COUNT(*) as count FROM analysis_results 
            WHERE analysis_date >= '{week_ago}'
        """, conn)
        stats['analyses'] = df['count'].iloc[0] if not df.empty else 0
        
        # Top ROI properties
        df = pd.read_sql_query("""
            SELECT p.address, ar.roi_estimate as roi
            FROM properties p
            JOIN analysis_results ar ON p.id = ar.property_id
            ORDER BY ar.roi_estimate DESC
            LIMIT 5
        """, conn)
        stats['top_properties'] = df.to_dict('records') if not df.empty else []
        
        conn.close()
        
        logger.info(f"Weekly report generated: {stats}")
        return stats
        
    except Exception as e:
        logger.error(f"Report generation error: {e}")
        return {'error': str(e)}


@celery.task(bind=True, name='tasks.analyze_property_async')
def analyze_property_async(self, property_data: dict, market_data: dict):
    """Async property analysis"""
    from str_analyzer import STRAnalyzer, PropertyData, MarketData
    
    try:
        analyzer = STRAnalyzer()
        
        prop = PropertyData(**property_data)
        market = MarketData(**market_data)
        
        result = analyzer.generate_comprehensive_analysis(prop, market)
        
        return {'success': True, 'analysis': result}
        
    except Exception as e:
        logger.error(f"Async analysis error: {e}")
        return {'success': False, 'error': str(e)}


@celery.task(bind=True, name='tasks.bulk_import_properties')
def bulk_import_properties(self, properties: list):
    """Bulk import properties from external source"""
    from str_analyzer import STRAnalyzer, PropertyData
    
    try:
        analyzer = STRAnalyzer()
        
        imported = 0
        failed = 0
        
        for prop_dict in properties:
            try:
                prop = PropertyData(
                    address=prop_dict.get('address', ''),
                    price=float(prop_dict.get('price', 0)),
                    bedrooms=int(prop_dict.get('bedrooms', 0)),
                    bathrooms=float(prop_dict.get('bathrooms', 0)),
                    sqft=int(prop_dict.get('sqft', 0)),
                    year_built=int(prop_dict.get('year_built', 0)),
                    property_type=prop_dict.get('property_type', 'other'),
                    city=prop_dict.get('city', ''),
                    state=prop_dict.get('state', ''),
                    zip_code=prop_dict.get('zip_code', '')
                )
                
                analyzer.store_property(prop)
                imported += 1
            except Exception as e:
                logger.error(f"Failed to import property: {e}")
                failed += 1
        
        return {'imported': imported, 'failed': failed}
        
    except Exception as e:
        logger.error(f"Bulk import error: {e}")
        return {'error': str(e)}
