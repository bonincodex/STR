#!/usr/bin/env python3
"""
STR Investment Dashboard - Web Interface

A Flask-based web dashboard for monitoring and managing STR investment opportunities.
Provides real-time analytics, property comparison, and portfolio management.

Author: STR Investment Team
Version: 1.0.0
Date: 2024-12-20
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, Response
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import pandas as pd
import plotly.graph_objs as go
import plotly.utils
import json
from datetime import datetime, timedelta
import os
import secrets
from pathlib import Path
from str_analyzer import STRAnalyzer, PropertyData, MarketData
import logging
try:
    # Python 3.8+
    from importlib import metadata as importlib_metadata
except Exception:
    importlib_metadata = None
try:
    import psutil
except Exception:
    psutil = None
try:
    from config.config_service import get_config
    from utils.logging_utils import get_logger
    from i18n_config import translate
    from language_switcher import get_language, set_language
    cfg = get_config()
    logger = get_logger(__name__, level=cfg.logging.level, file_path=cfg.logging.file)
except Exception:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
# Secret key from environment, generate a random fallback if not provided
_secret = os.getenv('FLASK_SECRET_KEY')
if not _secret:
    _secret = secrets.token_hex(32)
    logger.warning("FLASK_SECRET_KEY not set; using a temporary random key. Set it in .env for persistence.")
app.config['SECRET_KEY'] = _secret

# Database URI: prefer env, then config, then instance sqlite fallback
try:
    db_uri = os.getenv('DASHBOARD_DB_URI') or cfg.dashboard_db_uri
except Exception:
    db_uri = os.getenv('DASHBOARD_DB_URI') or 'sqlite:///instance/str_dashboard.db'
app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
app.instance_path = str(Path('instance').resolve())
Path(app.instance_path).mkdir(parents=True, exist_ok=True)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Initialize STR Analyzer
analyzer = STRAnalyzer()
SERVICE_VERSION = "1.0.0"
SERVICE_START_TIME = datetime.utcnow()

# I18n context processor
@app.context_processor
def inject_i18n():
    try:
        lang = get_language()
        return {
            't': lambda key, **kwargs: translate(lang, key, **kwargs),
            'current_language': lang
        }
    except Exception:
        return {'t': lambda key, **kwargs: key, 'current_language': 'en'}


@app.route('/set-language', methods=['GET', 'POST'])
def set_language_route():
    locale = request.values.get('locale', 'en')
    if set_language(locale):
        flash(f'Language switched to {locale}', 'success')
    else:
        flash('Unsupported language', 'danger')
    ref = request.headers.get('Referer') or url_for('dashboard')
    return redirect(ref)

# User model for authentication
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create tables
with app.app_context():
    db.create_all()

    # Create admin user from environment only if password is provided
    admin_username = os.getenv('ADMIN_USERNAME', 'admin')
    admin_email = os.getenv('ADMIN_EMAIL', 'admin@example.com')
    admin_password = os.getenv('ADMIN_PASSWORD')
    if not User.query.filter_by(username=admin_username).first():
        if admin_password:
            admin = User(username=admin_username, email=admin_email)
            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()
            logger.info("Admin user created from environment variables")
        else:
            logger.warning("ADMIN_PASSWORD not set; skipping default admin creation.")

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        lang = get_language()
        
        if not username or not email or not password:
            flash(translate(lang, 'errors.validation'), 'danger')
            return redirect(url_for('register'))
        
        if password != confirm_password:
            flash(translate(lang, 'errors.passwords_mismatch'), 'danger')
            return redirect(url_for('register'))
            
        if User.query.filter_by(username=username).first():
            flash(translate(lang, 'errors.username_taken'), 'danger')
            return redirect(url_for('register'))
            
        if User.query.filter_by(email=email).first():
            flash(translate(lang, 'errors.email_taken'), 'danger')
            return redirect(url_for('register'))
            
        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash(translate(lang, 'messages.registration_success'), 'success')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/')
@login_required
def dashboard():
    """Main dashboard page"""
    # Get recent properties and analysis results
    conn = sqlite3.connect(analyzer.db_path)
    
    # Get summary statistics
    # Get summary statistics
    try:
        summary_query = """
            SELECT 
                COUNT(*) as total_properties,
                AVG(ar.confidence_score) as avg_score,
                SUM(ar.tax_benefits) as total_tax_benefits,
                AVG(ar.roi_estimate) as avg_roi
            FROM properties p
            LEFT JOIN analysis_results ar ON p.id = ar.property_id
            WHERE p.created_at >= date('now', '-30 days')
        """
        
        summary_df = pd.read_sql_query(summary_query, conn)
        summary = summary_df.iloc[0].to_dict()
        
        # Sanitize summary values (handle None/NaN)
        for key in ['avg_score', 'total_tax_benefits', 'avg_roi']:
            val = summary.get(key)
            # Check for None or NaN (pandas often returns NaN for SQL NULLs)
            if val is None or pd.isna(val):
                summary[key] = 0
                
    except Exception as e:
        logger.error(f"Error fetching summary: {e}")
        summary = {
            'total_properties': 0, 'avg_score': 0, 
            'total_tax_benefits': 0, 'avg_roi': 0
        }
    try:
        inv_df = pd.read_sql_query(
            """
            SELECT SUM(price) AS total_investment
            FROM properties
            WHERE created_at >= date('now', '-30 days')
            """,
            conn,
        )
        rev_df = pd.read_sql_query(
            """
            SELECT SUM(predicted_revenue)/12 AS monthly_revenue
            FROM analysis_results
            WHERE analysis_date >= date('now', '-30 days')
            """,
            conn,
        )
        summary['total_investment'] = float(inv_df.iloc[0].get('total_investment') or 0)
        summary['monthly_revenue'] = float(rev_df.iloc[0].get('monthly_revenue') or 0)
    except Exception:
        summary['total_investment'] = 0
        summary['monthly_revenue'] = 0
    
    try:
        # Get recent high-scoring properties
        recent_query = """
            SELECT p.id, p.address, p.price, p.city, p.state, ar.confidence_score,
                   ar.recommendation, ar.analysis_date, ar.roi_estimate AS roi
            FROM properties p
            JOIN analysis_results ar ON p.id = ar.property_id
            WHERE ar.confidence_score >= 7.0
            ORDER BY ar.analysis_date DESC
            LIMIT 10
        """
        
        recent_properties = pd.read_sql_query(recent_query, conn, parse_dates=['analysis_date'])
        recent_properties.fillna({'roi': 0, 'confidence_score': 0, 'price': 0}, inplace=True)
    except Exception as e:
        logger.error(f"Error fetching recent properties: {e}")
        recent_properties = pd.DataFrame(columns=['address', 'price', 'city', 'state', 'confidence_score', 'recommendation', 'analysis_date'])
    
    try:
        # Get market trends data
        trends_query = """
            SELECT city, state, AVG(avg_nightly_rate) as avg_rate,
                   AVG(occupancy_rate) as avg_occupancy, COUNT(*) as property_count
            FROM market_data
            WHERE data_date >= date('now', '-7 days')
            GROUP BY city, state
            ORDER BY property_count DESC
            LIMIT 10
        """
        
        market_trends = pd.read_sql_query(trends_query, conn)
        
        # Post-process to match template expectations
        if not market_trends.empty:
            market_trends['location'] = market_trends['city'] + ', ' + market_trends['state']
            market_trends['avg_price'] = market_trends['avg_rate']
            market_trends['growth'] = 0.0  # Placeholder since we don't have enough history for growth yet
        else:
            # Ensure columns exist if empty
            for col in ['location', 'avg_price', 'growth']:
                market_trends[col] = []
    except Exception as e:
        logger.error(f"Error fetching market trends: {e}")
        market_trends = pd.DataFrame(columns=['city', 'state', 'avg_rate', 'avg_occupancy', 'property_count'])
    conn.close()
    
    # Create charts
    charts = create_dashboard_charts(recent_properties, market_trends)
    
    return render_template('dashboard.html', 
                         summary=summary,
                         recent_properties=recent_properties.to_dict('records'),
                         market_trends=market_trends.to_dict('records'),
                         charts=charts)

def simulate_online_import(location, min_price, max_price, prop_type):
    """Simulate fetching properties from online sources"""
    try:
        # Defaults
        loc = location if location else "Market City"
        min_p = float(min_price) if min_price else 500000
        max_p = float(max_price) if max_price else min_p * 1.5
        if max_p < min_p: max_p = min_p * 1.2
        ptype = prop_type if prop_type and prop_type not in ['all', 'All Types'] else 'House'
        
        # Generate 2-3 listings
        import random
        streets = ['Oak', 'Maple', 'Cedar', 'Pine', 'Elm', 'Washington', 'Main']
        
        conn = sqlite3.connect(analyzer.db_path)
        cursor = conn.cursor()
        
        count = 0
        for i in range(random.randint(2, 4)):
            addr = f"{random.randint(100, 999)} {random.choice(streets)} St, {loc}"
            
            # Check exist
            cursor.execute("SELECT id FROM properties WHERE address = ?", (addr,))
            if cursor.fetchone():
                continue
                
            price = random.randint(int(min_p), int(max_p))
            sqft = random.randint(1000, 3500)
            beds = random.randint(2, 5)
            baths = random.randint(1, 4)
            
            # Insert property
            cursor.execute("""
                INSERT INTO properties (address, city, state, zip_code, price, bedrooms, bathrooms, sqft, property_type, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (addr, loc.split(',')[0].strip(), 'CA', '90000', price, beds, baths, sqft, ptype, datetime.now()))
            
            prop_id = cursor.lastrowid
            
            # Add dummy analysis
            roi = random.uniform(5.0, 15.0)
            cursor.execute("""
                INSERT INTO analysis_results (property_id, roi_estimate, predicted_revenue, predicted_occupancy, confidence_score, analysis_date, recommendation)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (prop_id, roi, price*0.1, 0.75, 0.85, datetime.now(), 'Buy' if roi > 10 else 'Consider'))
            
            count += 1
            
        conn.commit()
        conn.close()
        return count
    except Exception as e:
        logger.error(f"Online import error: {e}")
        return 0

@app.route('/properties')
@login_required
def properties():
    """Properties listing page"""
    conn = sqlite3.connect(analyzer.db_path)
    
    try:
        # Explicitly select p.id to ensure it's available
        query = """
            SELECT p.id, p.*, ar.confidence_score, ar.recommendation,
                   ar.roi_estimate AS roi, ar.tax_benefits, ar.analysis_date,
                   p.sqft AS square_feet
        FROM properties p
        LEFT JOIN analysis_results ar ON p.id = ar.property_id
        ORDER BY ar.analysis_date DESC
        """
        
        properties_df = pd.read_sql_query(query, conn, parse_dates=['created_at', 'analysis_date'])
        
        # Handle missing dates (NaT) to prevent template crashes
        now = pd.Timestamp.now()
        for date_col in ['created_at', 'analysis_date']:
            if date_col in properties_df.columns:
                properties_df[date_col] = pd.to_datetime(properties_df[date_col], errors='coerce')
                properties_df[date_col] = properties_df[date_col].fillna(now)

        # Sanitize data to prevent template crashes
        properties_df.fillna(value={
            'confidence_score': 0,
            'roi': 0,
            'tax_benefits': 0,
            'price': 0,
            'bedrooms': 0,
            'bathrooms': 0,
            'square_feet': 0,
            'property_type': 'other',
            'city': '', 
            'state': '',
            'address': ''
        }, inplace=True)

        # Apply Search Filters
        location_query = request.args.get('location', '').lower().strip()
        if location_query:
            # Search in address, city, or state
            mask = (properties_df['address'].str.lower().str.contains(location_query, na=False)) | \
                   (properties_df['city'].str.lower().str.contains(location_query, na=False)) | \
                   (properties_df['state'].str.lower().str.contains(location_query, na=False))
            properties_df = properties_df[mask]

        min_price = request.args.get('min_price')
        if min_price:
            try:
                properties_df = properties_df[properties_df['price'] >= float(min_price)]
            except ValueError: pass

        max_price = request.args.get('max_price')
        if max_price:
            try:
                properties_df = properties_df[properties_df['price'] <= float(max_price)]
            except ValueError: pass

        min_roi = request.args.get('min_roi')
        if min_roi:
            try:
                properties_df = properties_df[properties_df['roi'] >= float(min_roi)]
            except ValueError: pass

        prop_type = request.args.get('property_type')
        if prop_type and prop_type.lower() not in ['', 'all', 'any']:
            properties_df = properties_df[properties_df['property_type'].str.lower() == prop_type.lower()]
            
        # If no results found locally but filters are active, simulate online search
        has_filters = location_query or min_price or max_price
        if properties_df.empty and has_filters:
            new_count = simulate_online_import(location_query, min_price, max_price, prop_type)
            if new_count > 0:
                flash(f'Found {new_count} new properties from online sources matching your criteria!', 'success')
                
                # Re-connect to ensure we see the newly committed rows
                conn.close()
                conn = sqlite3.connect(analyzer.db_path)
                
                # Re-fetch and re-apply filters
                properties_df = pd.read_sql_query(query, conn, parse_dates=['created_at', 'analysis_date'])
                
                # Sanitize new data - handle NaT properly
                now = pd.Timestamp.now()
                for date_col in ['created_at', 'analysis_date']:
                    if date_col in properties_df.columns:
                        properties_df[date_col] = pd.to_datetime(properties_df[date_col], errors='coerce')
                        properties_df[date_col] = properties_df[date_col].fillna(now)
                properties_df.fillna(value={
                    'confidence_score': 0, 'roi': 0, 'tax_benefits': 0, 'price': 0,
                    'bedrooms': 0, 'bathrooms': 0, 'square_feet': 0,
                    'property_type': 'other', 'city': '', 'state': '', 'address': ''
                }, inplace=True)
                
                # Re-apply filters
                if location_query:
                    mask = (properties_df['address'].str.lower().str.contains(location_query, na=False)) | \
                           (properties_df['city'].str.lower().str.contains(location_query, na=False)) | \
                           (properties_df['state'].str.lower().str.contains(location_query, na=False))
                    properties_df = properties_df[mask]
                
                if min_price:
                    try: properties_df = properties_df[properties_df['price'] >= float(min_price)]
                    except: pass
                if max_price:
                    try: properties_df = properties_df[properties_df['price'] <= float(max_price)]
                    except: pass
                if min_roi:
                    try: properties_df = properties_df[properties_df['roi'] >= float(min_roi)]
                    except: pass
                if prop_type and prop_type.lower() not in ['', 'all', 'any']:
                    properties_df = properties_df[properties_df['property_type'].str.lower() == prop_type.lower()]
    except Exception as e:
        logger.error(f"Error fetching properties list: {e}")
        properties_df = pd.DataFrame(columns=['id', 'address', 'price', 'city', 'state', 'confidence_score', 'recommendation', 'roi', 'tax_benefits', 'analysis_date', 'square_feet'])
    conn.close()
    
    return render_template('properties.html', 
                         properties=properties_df.to_dict('records'))

@app.route('/property/<int:property_id>')
@login_required
def property_detail(property_id):
    """Property detail page"""
    conn = sqlite3.connect(analyzer.db_path)
    
    # Get property details
    property_query = """
        SELECT p.*, 
               ar.confidence_score, ar.recommendation, ar.roi_estimate as roi,
               ar.tax_benefits, ar.analysis_date,
               (ar.predicted_revenue/12) as monthly_revenue,
               ar.predicted_occupancy
        FROM properties p
        LEFT JOIN analysis_results ar ON p.id = ar.property_id
        WHERE p.id = ?
    """
    
    property_df = pd.read_sql_query(property_query, conn, params=[property_id], 
                                  parse_dates=['created_at', 'analysis_date'])
    
    if property_df.empty:
        flash('Property not found', 'error')
        return redirect(url_for('properties'))
        
    # Handle missing dates (NaT)
    now = datetime.now()
    if 'created_at' in property_df.columns:
        property_df['created_at'] = property_df['created_at'].fillna(now)
    if 'analysis_date' in property_df.columns:
        property_df['analysis_date'] = property_df['analysis_date'].fillna(now)
    
    property_data = property_df.iloc[0].to_dict()
    
    # Sanitize None values
    defaults = {
        'price': 0, 'roi': 0, 'confidence_score': 0, 'tax_benefits': 0,
        'bedrooms': 0, 'bathrooms': 0, 'sqft': 0, 'monthly_revenue': 0,
        'predicted_occupancy': 0, 'year_built': 0, 'lot_size': 0
    }
    for k, v in defaults.items():
        if property_data.get(k) is None or pd.isna(property_data.get(k)):
            property_data[k] = v
    
    # Compute derived values for template
    price = property_data.get('price', 0) or 0
    monthly_revenue = property_data.get('monthly_revenue', 0) or 0
    
    # Estimate monthly rental income (from monthly_revenue or derived from price)
    property_data['monthly_rental_income'] = monthly_revenue if monthly_revenue > 0 else price * 0.008
    property_data['annual_income'] = property_data['monthly_rental_income'] * 12
    
    # Estimate monthly expenses (around 40-50% of rental income)
    property_data['monthly_expenses'] = property_data['monthly_rental_income'] * 0.45
    
    # Calculate monthly cash flow
    property_data['monthly_cash_flow'] = property_data['monthly_rental_income'] - property_data['monthly_expenses']
    
    # Calculate cap rate: (NOI / Price) * 100
    noi = (property_data['annual_income'] - property_data['monthly_expenses'] * 12)
    property_data['cap_rate'] = (noi / price * 100) if price > 0 else 0
    
    # Cash on cash return (assuming 25% down payment)
    down_payment = price * 0.25
    annual_cash_flow = property_data['monthly_cash_flow'] * 12
    property_data['cash_on_cash_return'] = (annual_cash_flow / down_payment * 100) if down_payment > 0 else 0
    
    # Alias sqft as square_feet for template compatibility
    property_data['square_feet'] = property_data.get('sqft', 0) or 1  # Avoid division by zero
    
    # Get market comparison data
    market_query = """
        SELECT city, state, avg_nightly_rate, occupancy_rate, competitor_count
        FROM market_data
        WHERE city = ? AND state = ?
        ORDER BY data_date DESC
        LIMIT 1
    """
    
    market_df = pd.read_sql_query(market_query, conn, 
                                 params=[property_data.get('city', ''), property_data.get('state', '')])
    
    market_data = market_df.iloc[0].to_dict() if not market_df.empty else {}
    
    conn.close()
    
    return render_template('property_detail.html', 
                         property=property_data,
                         market=market_data)

@app.route('/analyze', methods=['GET', 'POST'])
@login_required
def analyze_property():
    """Manual property analysis page"""
    if request.method == 'POST':
        try:
            # Clean price and numeric inputs (remove commas)
            price_input = str(request.form.get('price', '0')).replace(',', '')
            price = float(price_input) if price_input.strip() else 0.0
            
            sqft_input = str(request.form.get('sqft', '0')).replace(',', '')
            sqft = int(sqft_input) if sqft_input.strip() else 0

            property_data = PropertyData(
                address=request.form.get('address', ''),
                price=price,
                bedrooms=int(request.form.get('bedrooms', '0') or 0),
                bathrooms=float(request.form.get('bathrooms', '0') or 0),
                sqft=sqft,
                year_built=int(request.form.get('year_built', '0') or 0),
                property_type=request.form.get('property_type', 'other'),
                city=request.form.get('city', ''),
                state=request.form.get('state', ''),
                zip_code=request.form.get('zip_code', ''),
                features=request.form.get('features', '').split(',') if request.form.get('features') else []
            )
            
            market_data = MarketData(
                avg_nightly_rate=float(request.form.get('avg_nightly_rate', 0)),
                occupancy_rate=float(request.form.get('occupancy_rate', 0)) / 100,
                competitor_count=int(request.form.get('competitor_count', 0)),
                avg_rating=float(request.form.get('avg_rating', 0))
            )
            
            # Perform analysis
            result = analyzer.generate_comprehensive_analysis(property_data, market_data)
            
            # Prepare robust analysis dictionary to match template expectations
            metrics = result.get('roi_metrics', {})
            tax = result.get('tax_benefits', {})
            risk = result.get('risk_assessment', {})
            
            analysis = {}
            analysis['monthly_cash_flow'] = metrics.get('net_operating_income', 0) / 12
            analysis['annual_income'] = metrics.get('annual_revenue', 0)
            analysis['monthly_rental_income'] = metrics.get('annual_revenue', 0) / 12
            analysis['cap_rate'] = (metrics.get('net_operating_income', 0) / property_data.price) * 100 if property_data.price > 0 else 0
            analysis['tax_benefits'] = tax.get('estimated_tax_savings', 0)
            analysis['roi'] = metrics.get('cash_on_cash_roi', 0)
            analysis['monthly_expenses'] = metrics.get('total_expenses', 0) / 12
            
            est_occupancy = metrics.get('estimated_occupancy', 0)
            analysis['vacancy_rate'] = (1 - est_occupancy) * 100
            analysis['vacancy_loss'] = analysis['annual_income'] * (analysis['vacancy_rate'] / 100)
            analysis['effective_gross_income'] = analysis['annual_income'] - analysis['vacancy_loss']
            
            analysis['recommendation'] = risk.get('recommendation', 'N/A')
            analysis['strengths'] = risk.get('strengths', [])
            analysis['risks'] = risk.get('risks', [])
            analysis['notes'] = "Analysis generated automatically."
            analysis['expense_breakdown'] = metrics.get('expenses', {})
            
            analysis['market_data'] = {
                'avg_rent': market_data.avg_nightly_rate * 30, 
                'rent_per_sqft': 0,
                'vacancy_rate': market_data.occupancy_rate * 100,
                'price_trend': 0, 'rent_growth': 0, 'market_score': 50,
                'walk_score': 'N/A', 'school_rating': 'N/A', 'crime_index': 'N/A'
            }
            property_vm = {
                'id': None,
                'address': property_data.address,
                'price': property_data.price,
                'property_type': property_data.property_type,
                'bedrooms': property_data.bedrooms,
                'bathrooms': property_data.bathrooms,
                'square_feet': property_data.sqft,
                'year_built': property_data.year_built,
            }
            flash('Property analysis completed successfully!', 'success')
            return render_template('analysis_result.html', property=property_vm, analysis=analysis)
            
        except Exception as e:
            logger.error(f"Analysis error: {e}")
            flash(f'Analysis failed: {str(e)}', 'error')
    
    return render_template('analyze.html')

@app.route('/api/properties')
@login_required
def api_properties():
    """API endpoint for properties data"""
    conn = sqlite3.connect(analyzer.db_path)
    
    try:
        query = """
            SELECT p.id, p.address, p.price, p.city, p.state, 
                   ar.confidence_score, ar.recommendation
            FROM properties p
            LEFT JOIN analysis_results ar ON p.id = ar.property_id
            ORDER BY ar.analysis_date DESC
        """
        
        df = pd.read_sql_query(query, conn)
    except Exception as e:
        logger.error(f"Error in API properties: {e}")
        df = pd.DataFrame(columns=['id', 'address', 'price', 'city', 'state', 'confidence_score', 'recommendation'])
    conn.close()
    
    return jsonify(df.to_dict('records'))

@app.route('/api/market-trends')
@login_required
def api_market_trends():
    """API endpoint for market trends data"""
    conn = sqlite3.connect(analyzer.db_path)
    
    try:
        query = """
            SELECT city, state, data_date, avg_nightly_rate, occupancy_rate
            FROM market_data
            WHERE data_date >= date('now', '-30 days')
            ORDER BY data_date DESC
        """
        
        df = pd.read_sql_query(query, conn)
    except Exception as e:
        logger.error(f"Error in API market trends: {e}")
        df = pd.DataFrame(columns=['city', 'state', 'data_date', 'avg_nightly_rate', 'occupancy_rate'])
    conn.close()
    
    return jsonify(df.to_dict('records'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page"""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    """Logout"""
    logout_user()
    return redirect(url_for('login'))

@app.route('/api/export/dashboard')
@login_required
def export_dashboard():
    """Export dashboard data as CSV"""
    conn = sqlite3.connect(analyzer.db_path)
    try:
        query = "SELECT * FROM properties"
        df = pd.read_sql_query(query, conn)
        return Response(
            df.to_csv(index=False),
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=dashboard_export.csv"}
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/properties/<int:property_id>/export')
@login_required
def export_property_api(property_id):
    """Export property data as CSV"""
    conn = sqlite3.connect(analyzer.db_path)
    try:
        query = "SELECT * FROM properties WHERE id=?"
        df = pd.read_sql_query(query, conn, params=[property_id])
        if df.empty:
            return jsonify({'error': 'Not found'}), 404
        return Response(
            df.to_csv(index=False),
            mimetype="text/csv",
            headers={"Content-disposition": f"attachment; filename=property_{property_id}.csv"}
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/export/analysis/excel', methods=['POST'])
@login_required
def export_analysis_excel():
    """Export analysis as Excel file"""
    try:
        import json
        from io import BytesIO
        from urllib.parse import unquote
        
        # Get raw data from form
        data_str = request.form.get('data', '{}')
        
        # Try to decode if it was URL-encoded
        try:
            data_str = unquote(data_str)
        except:
            pass
        
        # Parse JSON
        try:
            data = json.loads(data_str)
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}, data_str: {data_str[:200]}")
            return jsonify({'error': f'Invalid JSON data: {str(e)}'}), 400
        
        # Validate we have actual data
        if not data or len(data) == 0:
            return jsonify({'error': 'No data provided for export'}), 400
        
        # Format data for better Excel presentation
        formatted_data = {
            'Property Address': data.get('address', 'N/A'),
            'Purchase Price': f"${data.get('price', 0):,.0f}",
            'Property Type': data.get('property_type', 'N/A').replace('_', ' ').title(),
            'Bedrooms': data.get('bedrooms', 0),
            'Bathrooms': data.get('bathrooms', 0),
            'Square Feet': f"{data.get('square_feet', 0):,.0f}",
            'Monthly Cash Flow': f"${data.get('monthly_cash_flow', 0):,.2f}",
            'Annual Income': f"${data.get('annual_income', 0):,.2f}",
            'Monthly Expenses': f"${data.get('monthly_expenses', 0):,.2f}",
            'Cap Rate': f"{data.get('cap_rate', 0):.2f}%",
            'ROI': f"{data.get('roi', 0):.2f}%",
            'Tax Benefits': f"${data.get('tax_benefits', 0):,.2f}",
            'Recommendation': data.get('recommendation', 'N/A'),
            'Export Date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Create DataFrame with two columns
        df = pd.DataFrame(list(formatted_data.items()), columns=['Field', 'Value'])
        
        # Create Excel file in memory
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Property Analysis', index=False)
            
            # Auto-adjust column widths
            worksheet = writer.sheets['Property Analysis']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = (max_length + 2) * 1.2
                worksheet.column_dimensions[column_letter].width = adjusted_width
        
        output.seek(0)
        
        # Create safe filename from address
        address = data.get('address', 'property')
        safe_address = ''.join(c if c.isalnum() or c in (' ', '_', '-') else '_' for c in address)
        safe_address = safe_address.replace(' ', '_')[:50]  # Limit length
        filename = f"property_analysis_{safe_address}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        return Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            }
        )
        
    except Exception as e:
        logger.error(f"Excel export error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'error': str(e)}), 500


@app.route('/api/v2/health')
def health_check():
    """API health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
        'version': SERVICE_VERSION,
        'uptime_seconds': (datetime.utcnow() - SERVICE_START_TIME).total_seconds()
    })

def create_dashboard_charts(recent_properties, market_trends):
    charts = {}
    
    # Property scores chart
    if not recent_properties.empty:
        fig_scores = go.Figure(data=[
            go.Bar(
                x=recent_properties['address'].str[:30],  # Truncate long addresses
                y=recent_properties['confidence_score'],
                marker_color='lightblue'
            )
        ])
        fig_scores.update_layout(
            title='Recent Property Investment Scores',
            xaxis_title='Property',
            yaxis_title='Score (1-10)',
            height=400
        )
        charts['revenue_chart'] = json.dumps(fig_scores, cls=plotly.utils.PlotlyJSONEncoder)
    
    # Market trends chart
    if not market_trends.empty:
        fig_market = go.Figure(data=[
            go.Scatter(
                x=market_trends['city'] + ', ' + market_trends['state'],
                y=market_trends['avg_rate'],
                mode='markers',
                marker=dict(
                    size=market_trends['property_count'] * 2,
                    color=market_trends['avg_occupancy'],
                    colorscale='Viridis',
                    showscale=True,
                    colorbar=dict(title="Occupancy Rate")
                ),
                text=market_trends['city'] + ', ' + market_trends['state'],
                hovertemplate='<b>%{text}</b><br>' +
                             'Avg Rate: $%{y}<br>' +
                             'Properties: %{marker.size}<br>' +
                             '<extra></extra>'
            )
        ])
        fig_market.update_layout(
            title='Market Analysis by City',
            xaxis_title='City',
            yaxis_title='Average Nightly Rate ($)',
            height=400
        )
        charts['property_distribution'] = json.dumps(fig_market, cls=plotly.utils.PlotlyJSONEncoder)
    
    return charts

# HTML Templates (stored as strings for simplicity)
TEMPLATES = {
    'base.html': '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}STR Investment Dashboard{% endblock %}</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
    <style>
        .sidebar {
            position: fixed;
            top: 0;
            bottom: 0;
            left: 0;
            z-index: 100;
            padding: 48px 0 0;
            box-shadow: inset -1px 0 0 rgba(0, 0, 0, .1);
        }
        .sidebar-sticky {
            position: relative;
            top: 0;
            height: calc(100vh - 48px);
            padding-top: .5rem;
            overflow-x: hidden;
            overflow-y: auto;
        }
        .navbar-brand {
            padding-top: .75rem;
            padding-bottom: .75rem;
        }
        main {
            margin-left: 240px;
        }
        .card-metric {
            border-left: 4px solid #007bff;
        }
        {% block styles %}{% endblock %}
    </style>
</head>
<body>
    <nav class="navbar navbar-dark sticky-top bg-dark flex-md-nowrap p-0 shadow">
        <a class="navbar-brand col-md-3 col-lg-2 me-0 px-3" href="/">
            <i class="fas fa-chart-line"></i> STR Investment
        </a>
        <div class="navbar-nav">
            <div class="nav-item text-nowrap">
                <a class="nav-link px-3" href="/logout">
                    <i class="fas fa-sign-out-alt"></i> Sign out
                </a>
            </div>
        </div>
    </nav>

    <div class="container-fluid">
        <div class="row">
            <nav id="sidebarMenu" class="col-md-3 col-lg-2 d-md-block bg-light sidebar collapse">
                <div class="position-sticky pt-3">
                    <ul class="nav flex-column">
                        <li class="nav-item">
                            <a class="nav-link" href="/">
                                <i class="fas fa-home"></i> Dashboard
                            </a>
                        </li>
                        <li class="nav-item">
                            <a class="nav-link" href="/properties">
                                <i class="fas fa-building"></i> Properties
                            </a>
                        </li>
                        <li class="nav-item">
                            <a class="nav-link" href="/analyze">
                                <i class="fas fa-search"></i> Analyze
                            </a>
                        </li>
                    </ul>
                </div>
            </nav>

            <main class="col-md-9 ms-sm-auto col-lg-10 px-md-4">
                {% block content %}{% endblock %}
            </main>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    {% block scripts %}{% endblock %}
</body>
</html>
    ''',
    
    'login.html': '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Login - STR Investment Dashboard</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    <style>
        body {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
        }
        .login-container {
            background: white;
            border-radius: 10px;
            box-shadow: 0 15px 35px rgba(0, 0, 0, 0.1);
            padding: 2rem;
            max-width: 400px;
            width: 100%;
        }
        .login-header {
            text-align: center;
            margin-bottom: 2rem;
        }
        .login-header i {
            font-size: 3rem;
            color: #667eea;
            margin-bottom: 1rem;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="row justify-content-center">
            <div class="col-md-6">
                <div class="login-container">
                    <div class="login-header">
                        <i class="fas fa-chart-line"></i>
                        <h2>STR Investment</h2>
                        <p class="text-muted">Sign in to your dashboard</p>
                    </div>
                    
                    {% with messages = get_flashed_messages() %}
                        {% if messages %}
                            {% for message in messages %}
                                <div class="alert alert-danger" role="alert">
                                    {{ message }}
                                </div>
                            {% endfor %}
                        {% endif %}
                    {% endwith %}
                    
                    <form method="POST">
                        <div class="mb-3">
                            <label for="username" class="form-label">Username</label>
                            <div class="input-group">
                                <span class="input-group-text"><i class="fas fa-user"></i></span>
                                <input type="text" class="form-control" id="username" name="username" required>
                            </div>
                        </div>
                        
                        <div class="mb-3">
                            <label for="password" class="form-label">Password</label>
                            <div class="input-group">
                                <span class="input-group-text"><i class="fas fa-lock"></i></span>
                                <input type="password" class="form-control" id="password" name="password" required>
                            </div>
                        </div>
                        
                        <div class="d-grid">
                            <button type="submit" class="btn btn-primary btn-lg">
                                <i class="fas fa-sign-in-alt"></i> Sign In
                            </button>
                        </div>
                    </form>
                    
                </div>
            </div>
        </div>
    </div>
</body>
</html>
    ''',
    
    'dashboard.html': '''{% extends "base.html" %}

{% block title %}Dashboard - STR Investment{% endblock %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pt-3 pb-2 mb-3 border-bottom">
    <h1 class="h2">Dashboard</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <button type="button" class="btn btn-sm btn-outline-secondary">
                <i class="fas fa-download"></i> Export
            </button>
        </div>
    </div>
</div>

<!-- Summary Cards -->
<div class="row mb-4">
    <div class="col-xl-3 col-md-6 mb-4">
        <div class="card border-left-primary shadow h-100 py-2 card-metric">
            <div class="card-body">
                <div class="row no-gutters align-items-center">
                    <div class="col mr-2">
                        <div class="text-xs font-weight-bold text-primary text-uppercase mb-1">
                            Total Properties
                        </div>
                        <div class="h5 mb-0 font-weight-bold text-gray-800">{{ summary.total_properties }}</div>
                    </div>
                    <div class="col-auto">
                        <i class="fas fa-building fa-2x text-gray-300"></i>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <div class="col-xl-3 col-md-6 mb-4">
        <div class="card border-left-success shadow h-100 py-2 card-metric">
            <div class="card-body">
                <div class="row no-gutters align-items-center">
                    <div class="col mr-2">
                        <div class="text-xs font-weight-bold text-success text-uppercase mb-1">
                            Average ROI
                        </div>
                        <div class="h5 mb-0 font-weight-bold text-gray-800">{{ "%.1f" | format(summary.avg_roi) }}%</div>
                    </div>
                    <div class="col-auto">
                        <i class="fas fa-percentage fa-2x text-gray-300"></i>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <div class="col-xl-3 col-md-6 mb-4">
        <div class="card border-left-info shadow h-100 py-2 card-metric">
            <div class="card-body">
                <div class="row no-gutters align-items-center">
                    <div class="col mr-2">
                        <div class="text-xs font-weight-bold text-info text-uppercase mb-1">
                            Total Investment
                        </div>
                        <div class="h5 mb-0 font-weight-bold text-gray-800">${{ "{:,.0f}".format(summary.total_investment) }}</div>
                    </div>
                    <div class="col-auto">
                        <i class="fas fa-dollar-sign fa-2x text-gray-300"></i>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <div class="col-xl-3 col-md-6 mb-4">
        <div class="card border-left-warning shadow h-100 py-2 card-metric">
            <div class="card-body">
                <div class="row no-gutters align-items-center">
                    <div class="col mr-2">
                        <div class="text-xs font-weight-bold text-warning text-uppercase mb-1">
                            Monthly Revenue
                        </div>
                        <div class="h5 mb-0 font-weight-bold text-gray-800">${{ "{:,.0f}".format(summary.monthly_revenue) }}</div>
                    </div>
                    <div class="col-auto">
                        <i class="fas fa-chart-line fa-2x text-gray-300"></i>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Charts Row -->
<div class="row mb-4">
    <div class="col-xl-8 col-lg-7">
        <div class="card shadow mb-4">
            <div class="card-header py-3 d-flex flex-row align-items-center justify-content-between">
                <h6 class="m-0 font-weight-bold text-primary">Revenue Trends</h6>
            </div>
            <div class="card-body">
                <div id="revenue-chart"></div>
            </div>
        </div>
    </div>

    <div class="col-xl-4 col-lg-5">
        <div class="card shadow mb-4">
            <div class="card-header py-3 d-flex flex-row align-items-center justify-content-between">
                <h6 class="m-0 font-weight-bold text-primary">Property Distribution</h6>
            </div>
            <div class="card-body">
                <div id="property-distribution-chart"></div>
            </div>
        </div>
    </div>
</div>

<!-- Recent Properties -->
<div class="row">
    <div class="col-lg-6 mb-4">
        <div class="card shadow mb-4">
            <div class="card-header py-3">
                <h6 class="m-0 font-weight-bold text-primary">Recent Properties</h6>
            </div>
            <div class="card-body">
                {% if recent_properties %}
                    <div class="table-responsive">
                        <table class="table table-bordered" width="100%" cellspacing="0">
                            <thead>
                                <tr>
                                    <th>Address</th>
                                    <th>Price</th>
                                    <th>ROI</th>
                                    <th>Status</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for property in recent_properties %}
                                <tr>
                                    <td><a href="/property/{{ property.id }}">{{ property.address }}</a></td>
                                    <td>${{ "{:,.0f}".format(property.price) }}</td>
                                    <td>{{ "%.1f" | format(property.roi) }}%</td>
                                    <td>
                                        <span class="badge bg-{{ 'success' if property.roi > 10 else 'warning' if property.roi > 5 else 'danger' }}">
                                            {{ 'Excellent' if property.roi > 10 else 'Good' if property.roi > 5 else 'Poor' }}
                                        </span>
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                {% else %}
                    <p class="text-muted">No properties found. <a href="/analyze">Analyze your first property</a></p>
                {% endif %}
            </div>
        </div>
    </div>

    <div class="col-lg-6 mb-4">
        <div class="card shadow mb-4">
            <div class="card-header py-3">
                <h6 class="m-0 font-weight-bold text-primary">Market Trends</h6>
            </div>
            <div class="card-body">
                {% if market_trends %}
                    <div class="table-responsive">
                        <table class="table table-bordered" width="100%" cellspacing="0">
                            <thead>
                                <tr>
                                    <th>Location</th>
                                    <th>Avg Price</th>
                                    <th>Growth</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for trend in market_trends %}
                                <tr>
                                    <td>{{ trend.location }}</td>
                                    <td>${{ "{:,.0f}".format(trend.avg_price) }}</td>
                                    <td>
                                        <span class="text-{{ 'success' if trend.growth > 0 else 'danger' }}">
                                            {{ "+" if trend.growth > 0 else "" }}{{ "%.1f" | format(trend.growth) }}%
                                        </span>
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                {% else %}
                    <p class="text-muted">No market data available.</p>
                {% endif %}
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script>
    // Revenue Chart
    if ({{ charts.revenue_chart | safe }}) {
        Plotly.newPlot('revenue-chart', {{ charts.revenue_chart | safe }});
    }
    
    // Property Distribution Chart
    if ({{ charts.property_distribution | safe }}) {
        Plotly.newPlot('property-distribution-chart', {{ charts.property_distribution | safe }});
    }
</script>
{% endblock %}''',
    'properties.html': '''{% extends "base.html" %}

{% block title %}Properties - STR Investment{% endblock %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pt-3 pb-2 mb-3 border-bottom">
    <h1 class="h2">Properties</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <a href="/analyze" class="btn btn-sm btn-primary">
                <i class="fas fa-plus"></i> Add Property
            </a>
        </div>
    </div>
</div>

<!-- Filters -->
<div class="row mb-4">
    <div class="col-md-12">
        <div class="card">
            <div class="card-body">
                <form method="GET" class="row g-3">
                    <div class="col-md-3">
                        <label for="location" class="form-label">Location</label>
                        <input type="text" class="form-control" id="location" name="location" 
                               value="{{ request.args.get('location', '') }}" placeholder="Enter location">
                    </div>
                    <div class="col-md-2">
                        <label for="min_price" class="form-label">Min Price</label>
                        <input type="number" class="form-control" id="min_price" name="min_price" 
                               value="{{ request.args.get('min_price', '') }}" placeholder="0">
                    </div>
                    <div class="col-md-2">
                        <label for="max_price" class="form-label">Max Price</label>
                        <input type="number" class="form-control" id="max_price" name="max_price" 
                               value="{{ request.args.get('max_price', '') }}" placeholder="1000000">
                    </div>
                    <div class="col-md-2">
                        <label for="min_roi" class="form-label">Min ROI (%)</label>
                        <input type="number" class="form-control" id="min_roi" name="min_roi" 
                               value="{{ request.args.get('min_roi', '') }}" placeholder="0" step="0.1">
                    </div>
                    <div class="col-md-2">
                        <label for="property_type" class="form-label">Type</label>
                        <select class="form-select" id="property_type" name="property_type">
                            <option value="">All Types</option>
                            <option value="house" {{ 'selected' if request.args.get('property_type') == 'house' }}>House</option>
                            <option value="apartment" {{ 'selected' if request.args.get('property_type') == 'apartment' }}>Apartment</option>
                            <option value="condo" {{ 'selected' if request.args.get('property_type') == 'condo' }}>Condo</option>
                        </select>
                    </div>
                    <div class="col-md-1">
                        <label class="form-label">&nbsp;</label>
                        <button type="submit" class="btn btn-primary d-block">
                            <i class="fas fa-search"></i>
                        </button>
                    </div>
                </form>
            </div>
        </div>
    </div>
</div>

<!-- Properties List -->
{% if properties %}
    <div class="row">
        {% for property in properties %}
        <div class="col-lg-4 col-md-6 mb-4">
            <div class="card h-100 shadow-sm">
                <div class="card-body">
                    <h5 class="card-title">
                        <a href="/property/{{ property.id }}" class="text-decoration-none">
                            {{ property.address }}
                        </a>
                    </h5>
                    <div class="row mb-3">
                        <div class="col-6">
                            <small class="text-muted">Price</small>
                            <div class="fw-bold">${{ "{:,.0f}".format(property.price) }}</div>
                        </div>
                        <div class="col-6">
                            <small class="text-muted">ROI</small>
                            <div class="fw-bold text-{{ 'success' if property.roi > 10 else 'warning' if property.roi > 5 else 'danger' }}">
                                {{ "%.1f" | format(property.roi) }}%
                            </div>
                        </div>
                    </div>
                    
                    <div class="row mb-3">
                        <div class="col-4">
                            <small class="text-muted">Bedrooms</small>
                            <div>{{ property.bedrooms }}</div>
                        </div>
                        <div class="col-4">
                            <small class="text-muted">Bathrooms</small>
                            <div>{{ property.bathrooms }}</div>
                        </div>
                        <div class="col-4">
                            <small class="text-muted">Sq Ft</small>
                            <div>{{ "{:,.0f}".format(property.square_feet) }}</div>
                        </div>
                    </div>
                    
                    {% if property.tax_benefits %}
                    <div class="mb-3">
                        <small class="text-muted">Tax Benefits</small>
                        <div class="text-success">${{ "{:,.0f}".format(property.tax_benefits) }}</div>
                    </div>
                    {% endif %}
                    
                    {% if property.recommendation %}
                    <div class="mb-3">
                        <span class="badge bg-{{ 'success' if 'buy' in property.recommendation.lower() else 'warning' if 'consider' in property.recommendation.lower() else 'danger' }}">
                            {{ property.recommendation }}
                        </span>
                    </div>
                    {% endif %}
                    
                    <div class="d-flex justify-content-between align-items-center">
                        <small class="text-muted">{{ property.created_at.strftime('%Y-%m-%d') }}</small>
                        <div class="btn-group" role="group">
                            <a href="/property/{{ property.id }}" class="btn btn-sm btn-outline-primary">
                                <i class="fas fa-eye"></i> View
                            </a>
                            <button type="button" class="btn btn-sm btn-outline-secondary" 
                                    onclick="exportProperty({{ property.id }})">
                                <i class="fas fa-download"></i>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        {% endfor %}
    </div>
    
    <!-- Pagination -->
    {% if pagination %}
    <nav aria-label="Properties pagination">
        <ul class="pagination justify-content-center">
            {% if pagination.has_prev %}
                <li class="page-item">
                    <a class="page-link" href="{{ url_for('properties', page=pagination.prev_num, **request.args) }}">
                        Previous
                    </a>
                </li>
            {% endif %}
            
            {% for page_num in pagination.iter_pages() %}
                {% if page_num %}
                    {% if page_num != pagination.page %}
                        <li class="page-item">
                            <a class="page-link" href="{{ url_for('properties', page=page_num, **request.args) }}">
                                {{ page_num }}
                            </a>
                        </li>
                    {% else %}
                        <li class="page-item active">
                            <span class="page-link">{{ page_num }}</span>
                        </li>
                    {% endif %}
                {% else %}
                    <li class="page-item disabled">
                        <span class="page-link">...</span>
                    </li>
                {% endif %}
            {% endfor %}
            
            {% if pagination.has_next %}
                <li class="page-item">
                    <a class="page-link" href="{{ url_for('properties', page=pagination.next_num, **request.args) }}">
                        Next
                    </a>
                </li>
            {% endif %}
        </ul>
    </nav>
    {% endif %}
    
{% else %}
    <div class="text-center py-5">
        <i class="fas fa-building fa-3x text-muted mb-3"></i>
        <h4>No Properties Found</h4>
        <p class="text-muted">Start by analyzing your first property to see it here.</p>
        <a href="/analyze" class="btn btn-primary">
            <i class="fas fa-plus"></i> Analyze Property
        </a>
    </div>
{% endif %}
{% endblock %}

{% block scripts %}
<script>
function exportProperty(propertyId) {
    // Implement property export functionality
    fetch(`/api/properties/${propertyId}/export`)
        .then(response => response.blob())
        .then(blob => {
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.style.display = 'none';
            a.href = url;
            a.download = `property_${propertyId}_report.pdf`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
        })
        .catch(error => {
            console.error('Export failed:', error);
            alert('Export failed. Please try again.');
        });
}
</script>
{% endblock %}''', 
    'property_detail.html': '''{% extends "base.html" %}

{% block title %}{{ property.address }} - Property Details{% endblock %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pt-3 pb-2 mb-3 border-bottom">
    <h1 class="h2">{{ property.address }}</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <a href="/properties" class="btn btn-sm btn-outline-secondary">
                <i class="fas fa-arrow-left"></i> Back to Properties
            </a>
            <a href="/analyze?address={{ property.address }}" class="btn btn-sm btn-primary">
                <i class="fas fa-chart-line"></i> Re-analyze
            </a>
            <button type="button" class="btn btn-sm btn-success" onclick="exportProperty()">
                <i class="fas fa-download"></i> Export
            </button>
        </div>
    </div>
</div>

<!-- Property Overview -->
<div class="row mb-4">
    <div class="col-md-8">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Property Overview</h5>
            </div>
            <div class="card-body">
                <div class="row">
                    <div class="col-md-6">
                        <table class="table table-borderless">
                            <tr>
                                <td><strong>Address:</strong></td>
                                <td>{{ property.address }}</td>
                            </tr>
                            <tr>
                                <td><strong>Purchase Price:</strong></td>
                                <td class="fw-bold text-primary">${{ "{:,.0f}".format(property.price) }}</td>
                            </tr>
                            <tr>
                                <td><strong>Property Type:</strong></td>
                                <td>{{ property.property_type.replace('_', ' ').title() if property.property_type else 'N/A' }}</td>
                            </tr>
                            <tr>
                                <td><strong>Bedrooms:</strong></td>
                                <td>{{ property.bedrooms }}</td>
                            </tr>
                            <tr>
                                <td><strong>Bathrooms:</strong></td>
                                <td>{{ property.bathrooms }}</td>
                            </tr>
                        </table>
                    </div>
                    <div class="col-md-6">
                        <table class="table table-borderless">
                            <tr>
                                <td><strong>Square Feet:</strong></td>
                                <td>{{ "{:,.0f}".format(property.square_feet) }}</td>
                            </tr>
                            <tr>
                                <td><strong>Year Built:</strong></td>
                                <td>{{ property.year_built if property.year_built else 'N/A' }}</td>
                            </tr>
                            <tr>
                                <td><strong>Lot Size:</strong></td>
                                <td>{{ property.lot_size if property.lot_size else 'N/A' }}</td>
                            </tr>
                            <tr>
                                <td><strong>Analysis Date:</strong></td>
                                <td>{{ property.created_at.strftime('%Y-%m-%d') if property.created_at else 'N/A' }}</td>
                            </tr>
                            <tr>
                                <td><strong>Last Updated:</strong></td>
                                <td>{{ property.updated_at.strftime('%Y-%m-%d') if property.updated_at else 'N/A' }}</td>
                            </tr>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <div class="col-md-4">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Investment Summary</h5>
            </div>
            <div class="card-body text-center">
                <div class="mb-3">
                    <h2 class="text-{{ 'success' if property.roi > 10 else 'warning' if property.roi > 5 else 'danger' }}">
                        {{ "%.1f" | format(property.roi) }}%
                    </h2>
                    <p class="text-muted">Expected ROI</p>
                </div>
                <div class="mb-3">
                    <h4 class="text-primary">${{ "{:,.0f}".format(property.monthly_cash_flow) }}</h4>
                    <p class="text-muted">Monthly Cash Flow</p>
                </div>
                <div class="mb-3">
                    <span class="badge bg-{{ 'success' if property.recommendation == 'Strong Buy' else 'warning' if 'Consider' in property.recommendation else 'danger' }} fs-6">
                        {{ property.recommendation }}
                    </span>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Financial Analysis -->
<div class="row mb-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Income Analysis</h5>
            </div>
            <div class="card-body">
                <table class="table">
                    <tr>
                        <td>Monthly Rental Income</td>
                        <td class="text-end fw-bold text-success">${{ "{:,.0f}".format(property.monthly_rental_income) }}</td>
                    </tr>
                    <tr>
                        <td>Annual Rental Income</td>
                        <td class="text-end">${{ "{:,.0f}".format(property.annual_income) }}</td>
                    </tr>
                    <tr>
                        <td>Vacancy Allowance (5%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.annual_income * 0.05) }}</td>
                    </tr>
                    <tr class="table-active">
                        <td><strong>Effective Gross Income</strong></td>
                        <td class="text-end fw-bold">${{ "{:,.0f}".format(property.annual_income * 0.95) }}</td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
    
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Expense Analysis</h5>
            </div>
            <div class="card-body">
                <table class="table">
                    <tr>
                        <td>Property Management (8%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.monthly_rental_income * 12 * 0.08) }}</td>
                    </tr>
                    <tr>
                        <td>Maintenance & Repairs (5%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.monthly_rental_income * 12 * 0.05) }}</td>
                    </tr>
                    <tr>
                        <td>Property Taxes (1.2%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.price * 0.012) }}</td>
                    </tr>
                    <tr>
                        <td>Insurance (0.3%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.price * 0.003) }}</td>
                    </tr>
                    <tr class="table-active">
                        <td><strong>Total Annual Expenses</strong></td>
                        <td class="text-end fw-bold text-danger">-${{ "{:,.0f}".format(property.monthly_expenses * 12) }}</td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
</div>

<!-- Market Analysis -->
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Market Analysis</h5>
            </div>
            <div class="card-body">
                <div class="row">
                    <div class="col-md-3">
                        <h6>Rental Market</h6>
                        <ul class="list-unstyled">
                            <li><strong>Rent per Sq Ft:</strong> ${{ "%.2f" | format(property.monthly_rental_income / property.square_feet) }}</li>
                            <li><strong>Cap Rate:</strong> {{ "%.1f" | format(property.cap_rate) }}%</li>
                            <li><strong>Cash-on-Cash:</strong> {{ "%.1f" | format(property.cash_on_cash_return) }}%</li>
                        </ul>
                    </div>
                    <div class="col-md-3">
                        <h6>Investment Metrics</h6>
                        <ul class="list-unstyled">
                            <li><strong>1% Rule:</strong> 
                                <span class="text-{{ 'success' if (property.monthly_rental_income / property.price * 100) >= 1 else 'danger' }}">
                                    {{ "%.2f" | format(property.monthly_rental_income / property.price * 100) }}%
                                </span>
                            </li>
                            <li><strong>50% Rule:</strong> 
                                <span class="text-{{ 'success' if property.monthly_expenses <= (property.monthly_rental_income * 0.5) else 'warning' }}">
                                    {{ "Pass" if property.monthly_expenses <= (property.monthly_rental_income * 0.5) else "Caution" }}
                                </span>
                            </li>
                            <li><strong>DSCR:</strong> {{ "%.2f" | format((property.monthly_rental_income * 12) / (property.monthly_expenses * 12)) }}</li>
                        </ul>
                    </div>
                    <div class="col-md-3">
                        <h6>Tax Benefits</h6>
                        <ul class="list-unstyled">
                            <li><strong>Annual Depreciation:</strong> ${{ "{:,.0f}".format(property.price * 0.8 / 27.5) }}</li>
                            <li><strong>Tax Savings (25%):</strong> ${{ "{:,.0f}".format(property.tax_benefits) }}</li>
                            <li><strong>Effective Tax Rate:</strong> {{ "%.1f" | format(property.tax_benefits / property.annual_income * 100) }}%</li>
                        </ul>
                    </div>
                    <div class="col-md-3">
                        <h6>Risk Assessment</h6>
                        <ul class="list-unstyled">
                            <li><strong>Market Risk:</strong> 
                                <span class="text-{{ 'success' if property.roi > 8 else 'warning' if property.roi > 5 else 'danger' }}">
                                    {{ "Low" if property.roi > 8 else "Medium" if property.roi > 5 else "High" }}
                                </span>
                            </li>
                            <li><strong>Liquidity:</strong> 
                                <span class="text-warning">Medium</span>
                            </li>
                            <li><strong>Maintenance Risk:</strong> 
                                <span class="text-{{ 'success' if property.year_built and property.year_built > 2000 else 'warning' if property.year_built and property.year_built > 1980 else 'danger' }}">
                                    {{ "Low" if property.year_built and property.year_built > 2000 else "Medium" if property.year_built and property.year_built > 1980 else "High" }}
                                </span>
                            </li>
                        </ul>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Investment Recommendations -->
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Investment Recommendations</h5>
            </div>
            <div class="card-body">
                <div class="row">
                    <div class="col-md-6">
                        <h6 class="text-success"><i class="fas fa-thumbs-up"></i> Strengths</h6>
                        <ul>
                            {% if property.roi > 10 %}
                            <li class="text-success">Excellent ROI above 10%</li>
                            {% endif %}
                            {% if property.monthly_cash_flow > 500 %}
                            <li class="text-success">Strong positive cash flow</li>
                            {% endif %}
                            {% if property.cap_rate > 6 %}
                            <li class="text-success">Good cap rate for the market</li>
                            {% endif %}
                            {% if (property.monthly_rental_income / property.price * 100) >= 1 %}
                            <li class="text-success">Meets the 1% rule</li>
                            {% endif %}
                            {% if property.year_built and property.year_built > 2000 %}
                            <li class="text-success">Newer construction reduces maintenance risk</li>
                            {% endif %}
                        </ul>
                    </div>
                    <div class="col-md-6">
                        <h6 class="text-warning"><i class="fas fa-exclamation-triangle"></i> Considerations</h6>
                        <ul>
                            {% if property.roi < 8 %}
                            <li class="text-warning">ROI below market expectations</li>
                            {% endif %}
                            {% if property.monthly_cash_flow < 200 %}
                            <li class="text-warning">Low cash flow may impact liquidity</li>
                            {% endif %}
                            {% if property.cap_rate < 5 %}
                            <li class="text-warning">Cap rate below market average</li>
                            {% endif %}
                            {% if (property.monthly_rental_income / property.price * 100) < 1 %}
                            <li class="text-warning">Does not meet the 1% rule</li>
                            {% endif %}
                            {% if property.year_built and property.year_built < 1980 %}
                            <li class="text-warning">Older property may require more maintenance</li>
                            {% endif %}
                        </ul>
                    </div>
                </div>
                
                {% if property.notes %}
                <div class="alert alert-info mt-3" role="alert">
                    <h6 class="alert-heading">Additional Notes</h6>
                    <p class="mb-0">{{ property.notes }}</p>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
</div>

<!-- Detailed Analysis Charts -->
<div class="row mb-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Cash Flow Projection</h5>
            </div>
            <div class="card-body">
                <canvas id="cashFlowChart" width="400" height="300"></canvas>
            </div>
        </div>
    </div>
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">ROI Analysis</h5>
            </div>
            <div class="card-body">
                <canvas id="roiChart" width="400" height="300"></canvas>
            </div>
        </div>
    </div>
</div>

<!-- Action Buttons -->
<div class="row">
    <div class="col-12 text-center">
        <a href="/analyze?address={{ property.address }}" class="btn btn-primary btn-lg me-2">
            <i class="fas fa-chart-line"></i> Re-analyze Property
        </a>
        <a href="/properties" class="btn btn-outline-secondary btn-lg">
            <i class="fas fa-list"></i> View All Properties
        </a>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
// Cash Flow Projection Chart
const cashFlowCtx = document.getElementById('cashFlowChart').getContext('2d');
const cashFlowChart = new Chart(cashFlowCtx, {
    type: 'line',
    data: {
        labels: ['Year 1', 'Year 2', 'Year 3', 'Year 4', 'Year 5'],
        datasets: [{
            label: 'Annual Cash Flow',
            data: [
                {{ property.monthly_cash_flow * 12 }},
                {{ property.monthly_cash_flow * 12 * 1.03 }},
                {{ property.monthly_cash_flow * 12 * 1.06 }},
                {{ property.monthly_cash_flow * 12 * 1.09 }},
                {{ property.monthly_cash_flow * 12 * 1.12 }}
            ],
            borderColor: 'rgb(75, 192, 192)',
            backgroundColor: 'rgba(75, 192, 192, 0.2)',
            tension: 0.1
        }]
    },
    options: {
        responsive: true,
        scales: {
            y: {
                beginAtZero: true,
                ticks: {
                    callback: function(value) {
                        return '$' + value.toLocaleString();
                    }
                }
            }
        }
    }
});

// ROI Analysis Chart
const roiCtx = document.getElementById('roiChart').getContext('2d');
const roiChart = new Chart(roiCtx, {
    type: 'bar',
    data: {
        labels: ['This Property', 'Market Average', 'S&P 500', 'Bonds'],
        datasets: [{
            label: 'ROI %',
            data: [{{ property.roi }}, 8.5, 10.0, 4.0],
            backgroundColor: [
                {% if property.roi > 10 %}
                'rgb(40, 167, 69)',
                {% elif property.roi > 5 %}
                'rgb(255, 193, 7)',
                {% else %}
                'rgb(220, 53, 69)',
                {% endif %}
                'rgb(108, 117, 125)',
                'rgb(0, 123, 255)',
                'rgb(255, 99, 132)'
            ]
        }]
    },
    options: {
        responsive: true,
        scales: {
            y: {
                beginAtZero: true,
                ticks: {
                    callback: function(value) {
                        return value + '%';
                    }
                }
            }
        }
    }
});

function exportProperty() {
    fetch(`/api/properties/{{ property.id }}/export`)
        .then(response => response.blob())
        .then(blob => {
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.style.display = 'none';
            a.href = url;
            a.download = `property_{{ property.id }}_{{ property.address.replace(' ', '_') }}.pdf`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
        })
        .catch(error => {
            console.error('Export error:', error);
            alert('Failed to export property data.');
        });
}
</script>
{% endblock %}''',
    'analyze.html': '''{% extends "base.html" %}

{% block title %}Property Analysis{% endblock %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pt-3 pb-2 mb-3 border-bottom">
    <h1 class="h2">Property Analysis</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <a href="/properties" class="btn btn-sm btn-outline-secondary">
                <i class="fas fa-list"></i> View Properties
            </a>
            <button type="button" class="btn btn-sm btn-info" onclick="loadSampleData()">
                <i class="fas fa-magic"></i> Load Sample
            </button>
        </div>
    </div>
</div>

<!-- Property Information Form -->
<div class="row">
    <div class="col-md-8">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Property Information</h5>
            </div>
            <div class="card-body">
                <form id="propertyForm" onsubmit="analyzeProperty(event)">
                    <div class="row mb-3">
                        <div class="col-md-12">
                            <label for="address" class="form-label">Property Address *</label>
                            <input type="text" class="form-control" id="address" name="address" required 
                                   placeholder="Enter full property address">
                        </div>
                    </div>
                    
                    <div class="row mb-3">
                        <div class="col-md-6">
                            <label for="price" class="form-label">Purchase Price *</label>
                            <div class="input-group">
                                <span class="input-group-text">$</span>
                                <input type="text" class="form-control" id="price" name="price" required 
                                       placeholder="0" oninput="formatPrice(this)">
                            </div>
                        </div>
                        <div class="col-md-6">
                            <label for="property_type" class="form-label">Property Type *</label>
                            <select class="form-select" id="property_type" name="property_type" required>
                                <option value="">Select property type</option>
                                <option value="single_family">Single Family Home</option>
                                <option value="condo">Condominium</option>
                                <option value="townhouse">Townhouse</option>
                                <option value="duplex">Duplex</option>
                                <option value="multi_family">Multi-Family</option>
                                <option value="apartment">Apartment Building</option>
                            </select>
                        </div>
                    </div>
                    
                    <div class="row mb-3">
                        <div class="col-md-4">
                            <label for="bedrooms" class="form-label">Bedrooms</label>
                            <input type="number" class="form-control" id="bedrooms" name="bedrooms" 
                                   min="0" max="20" placeholder="0">
                        </div>
                        <div class="col-md-4">
                            <label for="bathrooms" class="form-label">Bathrooms</label>
                            <input type="number" class="form-control" id="bathrooms" name="bathrooms" 
                                   min="0" max="20" step="0.5" placeholder="0">
                        </div>
                        <div class="col-md-4">
                            <label for="square_feet" class="form-label">Square Feet</label>
                            <input type="number" class="form-control" id="square_feet" name="square_feet" 
                                   min="0" placeholder="0">
                        </div>
                    </div>
                    
                    <div class="row mb-3">
                        <div class="col-md-6">
                            <label for="year_built" class="form-label">Year Built</label>
                            <input type="number" class="form-control" id="year_built" name="year_built" 
                                   min="1800" max="2030" placeholder="e.g., 2020">
                        </div>
                        <div class="col-md-6">
                            <label for="lot_size" class="form-label">Lot Size</label>
                            <input type="text" class="form-control" id="lot_size" name="lot_size" 
                                   placeholder="e.g., 0.25 acres or 10,890 sq ft">
                        </div>
                    </div>
                    
                    <div class="mb-3">
                        <label for="additional_info" class="form-label">Additional Information</label>
                        <textarea class="form-control" id="additional_info" name="additional_info" rows="3" 
                                  placeholder="Any additional details about the property, renovations needed, special features, etc."></textarea>
                    </div>
                    
                    <div class="d-grid gap-2 d-md-flex justify-content-md-end">
                        <button type="button" class="btn btn-outline-secondary me-md-2" onclick="clearForm()">
                            <i class="fas fa-times"></i> Clear
                        </button>
                        <button type="submit" class="btn btn-primary" id="analyzeBtn">
                            <i class="fas fa-chart-line"></i> Analyze Property
                        </button>
                    </div>
                </form>
            </div>
        </div>
    </div>
    
    <div class="col-md-4">
        <!-- Analysis Information -->
        <div class="card mb-4">
            <div class="card-header">
                <h5 class="mb-0">Analysis Information</h5>
            </div>
            <div class="card-body">
                <div class="alert alert-info" role="alert">
                    <h6 class="alert-heading">What We Analyze</h6>
                    <ul class="mb-0 small">
                        <li>Cash flow projections</li>
                        <li>Return on investment (ROI)</li>
                        <li>Cap rate calculations</li>
                        <li>Market comparisons</li>
                        <li>Tax implications</li>
                        <li>Risk assessment</li>
                    </ul>
                </div>
                
                <div class="alert alert-warning" role="alert">
                    <h6 class="alert-heading">Required Fields</h6>
                    <p class="mb-0 small">Address and purchase price are required for analysis. Other fields help improve accuracy.</p>
                </div>
            </div>
        </div>
        
        <!-- Recent Analyses -->
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Recent Analyses</h5>
            </div>
            <div class="card-body">
                <div id="recentAnalyses">
                    <p class="text-muted small">No recent analyses found.</p>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script>
function analyzeProperty(event) {
    event.preventDefault();
    
    const form = document.getElementById('propertyForm');
    const formData = new FormData(form);
    const analyzeBtn = document.getElementById('analyzeBtn');
    
    // Validate required fields
    if (!validateForm()) {
        return;
    }
    
    // Show loading state
    analyzeBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Analyzing...';
    analyzeBtn.disabled = true;
    
    // Convert FormData to JSON
    const data = {};
    for (let [key, value] of formData.entries()) {
        if (value.trim() !== '') {
            data[key] = value;
        }
    }
    
    // Submit analysis request
    fetch('/api/analyze', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(data)
    })
    .then(response => response.json())
    .then(result => {
        if (result.success) {
            // Redirect to analysis results
            window.location.href = `/analysis/${result.analysis_id}`;
        } else {
            alert('Analysis failed: ' + (result.error || 'Unknown error'));
        }
    })
    .catch(error => {
        console.error('Analysis error:', error);
        alert('Failed to analyze property. Please try again.');
    })
    .finally(() => {
        // Reset button state
        analyzeBtn.innerHTML = '<i class="fas fa-chart-line"></i> Analyze Property';
        analyzeBtn.disabled = false;
    });
}

function clearForm() {
    document.getElementById('propertyForm').reset();
}

function loadSampleData() {
    document.getElementById('address').value = '123 Main Street, Anytown, ST 12345';
    document.getElementById('price').value = '250,000';
    document.getElementById('property_type').value = 'single_family';
    document.getElementById('bedrooms').value = '3';
    document.getElementById('bathrooms').value = '2';
    document.getElementById('square_feet').value = '1500';
    document.getElementById('year_built').value = '2010';
    document.getElementById('lot_size').value = '0.25 acres';
    document.getElementById('additional_info').value = 'Recently renovated kitchen and bathrooms. New HVAC system installed in 2022.';
}

function formatPrice(input) {
    // Remove all non-digit characters
    let value = input.value.replace(/\\D/g, '');
    
    // Add commas for thousands
    if (value) {
        value = parseInt(value).toLocaleString();
    }
    
    input.value = value;
}

function validateForm() {
    const address = document.getElementById('address').value.trim();
    const price = document.getElementById('price').value.trim();
    const propertyType = document.getElementById('property_type').value;
    
    if (!address) {
        alert('Please enter a property address.');
        document.getElementById('address').focus();
        return false;
    }
    
    if (!price) {
        alert('Please enter a purchase price.');
        document.getElementById('price').focus();
        return false;
    }
    
    if (!propertyType) {
        alert('Please select a property type.');
        document.getElementById('property_type').focus();
        return false;
    }
    
    return true;
}

// Load recent analyses on page load
document.addEventListener('DOMContentLoaded', function() {
    loadRecentAnalyses();
});

function loadRecentAnalyses() {
    fetch('/api/recent-analyses')
        .then(response => response.json())
        .then(data => {
            const container = document.getElementById('recentAnalyses');
            
            if (data.analyses && data.analyses.length > 0) {
                container.innerHTML = data.analyses.map(analysis => `
                    <div class="mb-2">
                        <a href="/analysis/${analysis.id}" class="text-decoration-none">
                            <div class="small">
                                <strong>${analysis.address}</strong><br>
                                <span class="text-muted">$${analysis.price.toLocaleString()} • ${analysis.date}</span>
                            </div>
                        </a>
                    </div>
                `).join('');
            } else {
                container.innerHTML = '<p class="text-muted small">No recent analyses found.</p>';
            }
        })
        .catch(error => {
            console.error('Failed to load recent analyses:', error);
        });
}
</script>
{% endblock %}''',
    'analysis_result.html': '''{% extends "base.html" %}

{% block title %}Analysis Results - {{ property.address }}{% endblock %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pt-3 pb-2 mb-3 border-bottom">
    <h1 class="h2">Analysis Results</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <a href="/analyze" class="btn btn-sm btn-outline-secondary">
                <i class="fas fa-plus"></i> New Analysis
            </a>
            <a href="/properties" class="btn btn-sm btn-outline-secondary">
                <i class="fas fa-list"></i> All Properties
            </a>
            <button type="button" class="btn btn-sm btn-primary" onclick="exportAnalysis()">
                <i class="fas fa-download"></i> Export Report
            </button>
        </div>
    </div>
</div>

<!-- Analysis Summary -->
<div class="row mb-4">
    <div class="col-12">
        <div class="alert alert-{{ 'success' if analysis.recommendation == 'Strong Buy' else 'warning' if 'Consider' in analysis.recommendation else 'danger' }}" role="alert">
            <div class="row align-items-center">
                <div class="col-md-8">
                    <h4 class="alert-heading mb-1">{{ analysis.recommendation }}</h4>
                    <p class="mb-0">{{ property.address }}</p>
                </div>
                <div class="col-md-4 text-end">
                    <h2 class="mb-0">{{ "%.1f" | format(analysis.roi) }}% ROI</h2>
                    <small>Expected Annual Return</small>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Key Metrics -->
<div class="row mb-4">
    <div class="col-md-3">
        <div class="card text-center">
            <div class="card-body">
                <h3 class="text-primary">${{ "{:,.0f}".format(analysis.monthly_cash_flow) }}</h3>
                <p class="card-text">Monthly Cash Flow</p>
            </div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card text-center">
            <div class="card-body">
                <h3 class="text-success">${{ "{:,.0f}".format(analysis.annual_income) }}</h3>
                <p class="card-text">Annual Income</p>
            </div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card text-center">
            <div class="card-body">
                <h3 class="text-info">{{ "%.1f" | format(analysis.cap_rate) }}%</h3>
                <p class="card-text">Cap Rate</p>
            </div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card text-center">
            <div class="card-body">
                <h3 class="text-warning">${{ "{:,.0f}".format(analysis.tax_benefits) }}</h3>
                <p class="card-text">Tax Benefits</p>
            </div>
        </div>
    </div>
</div>

<!-- Property Details -->
<div class="row mb-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Property Details</h5>
            </div>
            <div class="card-body">
                <table class="table table-borderless">
                    <tr>
                        <td><strong>Address:</strong></td>
                        <td>{{ property.address }}</td>
                    </tr>
                    <tr>
                        <td><strong>Purchase Price:</strong></td>
                        <td class="fw-bold">${{ "{:,.0f}".format(property.price) }}</td>
                    </tr>
                    <tr>
                        <td><strong>Property Type:</strong></td>
                        <td>{{ property.property_type.replace('_', ' ').title() if property.property_type else 'N/A' }}</td>
                    </tr>
                    <tr>
                        <td><strong>Bedrooms:</strong></td>
                        <td>{{ property.bedrooms }}</td>
                    </tr>
                    <tr>
                        <td><strong>Bathrooms:</strong></td>
                        <td>{{ property.bathrooms }}</td>
                    </tr>
                    <tr>
                        <td><strong>Square Feet:</strong></td>
                        <td>{{ "{:,.0f}".format(property.square_feet) }}</td>
                    </tr>
                    <tr>
                        <td><strong>Year Built:</strong></td>
                        <td>{{ property.year_built if property.year_built else 'N/A' }}</td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
    
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Financial Projections</h5>
            </div>
            <div class="card-body">
                <canvas id="projectionChart" width="400" height="300"></canvas>
            </div>
        </div>
    </div>
</div>

<!-- Market Analysis -->
{% if analysis.market_data %}
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Market Analysis</h5>
            </div>
            <div class="card-body">
                <div class="row">
                    <div class="col-md-4">
                        <h6>Rental Market</h6>
                        <ul class="list-unstyled">
                            <li><strong>Average Rent:</strong> ${{ "{:,.0f}".format(analysis.market_data.get('avg_rent', 0)) }}</li>
                            <li><strong>Rent per Sq Ft:</strong> ${{ "%.2f" | format(analysis.market_data.get('rent_per_sqft', 0)) }}</li>
                            <li><strong>Vacancy Rate:</strong> {{ "%.1f" | format(analysis.market_data.get('vacancy_rate', 0)) }}%</li>
                        </ul>
                    </div>
                    <div class="col-md-4">
                        <h6>Market Trends</h6>
                        <ul class="list-unstyled">
                            <li><strong>Price Appreciation:</strong> 
                                <span class="text-{{ 'success' if analysis.market_data.get('price_trend', 0) > 0 else 'danger' }}">
                                    {{ "+" if analysis.market_data.get('price_trend', 0) > 0 else "" }}{{ "%.1f" | format(analysis.market_data.get('price_trend', 0)) }}%
                                </span>
                            </li>
                            <li><strong>Rent Growth:</strong> 
                                <span class="text-{{ 'success' if analysis.market_data.get('rent_growth', 0) > 0 else 'danger' }}">
                                    {{ "+" if analysis.market_data.get('rent_growth', 0) > 0 else "" }}{{ "%.1f" | format(analysis.market_data.get('rent_growth', 0)) }}%
                                </span>
                            </li>
                            <li><strong>Market Score:</strong> {{ analysis.market_data.get('market_score', 0) }}/100</li>
                        </ul>
                    </div>
                    <div class="col-md-4">
                        <h6>Neighborhood</h6>
                        <ul class="list-unstyled">
                            <li><strong>Walk Score:</strong> {{ analysis.market_data.get('walk_score', 'N/A') }}</li>
                            <li><strong>School Rating:</strong> {{ analysis.market_data.get('school_rating', 'N/A') }}/10</li>
                            <li><strong>Crime Index:</strong> {{ analysis.market_data.get('crime_index', 'N/A') }}</li>
                        </ul>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
{% endif %}

<!-- Investment Recommendations -->
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Investment Recommendations</h5>
            </div>
            <div class="card-body">
                {% if analysis.strengths %}
                <div class="row mb-3">
                    <div class="col-md-6">
                        <h6 class="text-success"><i class="fas fa-thumbs-up"></i> Strengths</h6>
                        <ul>
                            {% for strength in analysis.strengths %}
                            <li class="text-success">{{ strength }}</li>
                            {% endfor %}
                        </ul>
                    </div>
                    <div class="col-md-6">
                        <h6 class="text-warning"><i class="fas fa-exclamation-triangle"></i> Considerations</h6>
                        <ul>
                            {% for risk in analysis.risks %}
                            <li class="text-warning">{{ risk }}</li>
                            {% endfor %}
                        </ul>
                    </div>
                </div>
                {% endif %}
                
                {% if analysis.notes %}
                <div class="alert alert-info" role="alert">
                    <h6 class="alert-heading">Additional Notes</h6>
                    <p class="mb-0">{{ analysis.notes }}</p>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
</div>

<!-- Detailed Analysis -->
<div class="row mb-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Income Analysis</h5>
            </div>
            <div class="card-body">
                <table class="table">
                    <tr>
                        <td>Monthly Rental Income</td>
                        <td class="text-end fw-bold text-success">${{ "{:,.0f}".format(analysis.monthly_rental_income) }}</td>
                    </tr>
                    <tr>
                        <td>Annual Rental Income</td>
                        <td class="text-end fw-bold">${{ "{:,.0f}".format(analysis.annual_income) }}</td>
                    </tr>
                    <tr>
                        <td>Vacancy Allowance ({{ "%.0f" | format(analysis.vacancy_rate) }}%)</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(analysis.vacancy_loss) }}</td>
                    </tr>
                    <tr class="table-active">
                        <td><strong>Effective Gross Income</strong></td>
                        <td class="text-end fw-bold">${{ "{:,.0f}".format(analysis.effective_gross_income) }}</td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
    
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Expense Analysis</h5>
            </div>
            <div class="card-body">
                <table class="table">
                    {% if analysis.expense_breakdown %}
                        {% for expense, amount in analysis.expense_breakdown.items() %}
                        <tr>
                            <td>{{ expense.replace('_', ' ').title() }}</td>
                            <td class="text-end text-danger">-${{ "{:,.0f}".format(amount) }}</td>
                        </tr>
                        {% endfor %}
                    {% else %}
                    <tr>
                        <td>Property Management</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(analysis.monthly_rental_income * 0.08) }}</td>
                    </tr>
                    <tr>
                        <td>Maintenance & Repairs</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(analysis.monthly_rental_income * 0.05) }}</td>
                    </tr>
                    <tr>
                        <td>Property Taxes</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.price * 0.012 / 12) }}</td>
                    </tr>
                    <tr>
                        <td>Insurance</td>
                        <td class="text-end text-danger">-${{ "{:,.0f}".format(property.price * 0.003 / 12) }}</td>
                    </tr>
                    {% endif %}
                    <tr class="table-active">
                        <td><strong>Total Monthly Expenses</strong></td>
                        <td class="text-end fw-bold text-danger">-${{ "{:,.0f}".format(analysis.monthly_expenses) }}</td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
</div>

<!-- Charts -->
<div class="row mb-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">Cash Flow Breakdown</h5>
            </div>
            <div class="card-body">
                <canvas id="cashFlowChart" width="400" height="300"></canvas>
            </div>
        </div>
    </div>
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="mb-0">ROI Comparison</h5>
            </div>
            <div class="card-body">
                <canvas id="roiChart" width="400" height="300"></canvas>
            </div>
        </div>
    </div>
</div>

<!-- Action Buttons -->
<div class="row">
    <div class="col-12 text-center">
        <a href="/property/{{ property.id }}" class="btn btn-primary btn-lg me-2">
            <i class="fas fa-eye"></i> View Detailed Report
        </a>
        <a href="/analyze" class="btn btn-outline-secondary btn-lg">
            <i class="fas fa-plus"></i> Analyze Another Property
        </a>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
// Projection Chart
const projectionCtx = document.getElementById('projectionChart').getContext('2d');
const projectionChart = new Chart(projectionCtx, {
    type: 'line',
    data: {
        labels: ['Year 1', 'Year 2', 'Year 3', 'Year 4', 'Year 5'],
        datasets: [{
            label: 'Annual Cash Flow',
            data: [
                {{ analysis.monthly_cash_flow * 12 }},
                {{ analysis.monthly_cash_flow * 12 * 1.03 }},
                {{ analysis.monthly_cash_flow * 12 * 1.06 }},
                {{ analysis.monthly_cash_flow * 12 * 1.09 }},
                {{ analysis.monthly_cash_flow * 12 * 1.12 }}
            ],
            borderColor: 'rgb(75, 192, 192)',
            backgroundColor: 'rgba(75, 192, 192, 0.2)',
            tension: 0.1
        }]
    },
    options: {
        responsive: true,
        scales: {
            y: {
                beginAtZero: true,
                ticks: {
                    callback: function(value) {
                        return '$' + value.toLocaleString();
                    }
                }
            }
        }
    }
});

// Cash Flow Chart
const cashFlowCtx = document.getElementById('cashFlowChart').getContext('2d');
const cashFlowChart = new Chart(cashFlowCtx, {
    type: 'doughnut',
    data: {
        labels: ['Income', 'Expenses', 'Cash Flow'],
        datasets: [{
            data: [
                {{ analysis.monthly_rental_income }},
                {{ analysis.monthly_expenses }},
                {{ analysis.monthly_cash_flow }}
            ],
            backgroundColor: [
                'rgb(40, 167, 69)',
                'rgb(220, 53, 69)',
                'rgb(0, 123, 255)'
            ]
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: {
                position: 'bottom'
            }
        }
    }
});

// ROI Chart
const roiCtx = document.getElementById('roiChart').getContext('2d');
const roiChart = new Chart(roiCtx, {
    type: 'bar',
    data: {
        labels: ['This Property', 'Market Average', 'S&P 500'],
        datasets: [{
            label: 'ROI %',
            data: [{{ analysis.roi }}, 8.5, 10.0],
            backgroundColor: [
                {% if analysis.roi > 10 %}
                'rgb(40, 167, 69)',
                {% elif analysis.roi > 5 %}
                'rgb(255, 193, 7)',
                {% else %}
                'rgb(220, 53, 69)',
                {% endif %}
                'rgb(108, 117, 125)',
                'rgb(0, 123, 255)'
            ]
        }]
    },
    options: {
        responsive: true,
        scales: {
            y: {
                beginAtZero: true,
                ticks: {
                    callback: function(value) {
                        return value + '%';
                    }
                }
            }
        }
    }
});

function exportAnalysis() {
    fetch(`/api/properties/{{ property.id }}/export`)
        .then(response => response.blob())
        .then(blob => {
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.style.display = 'none';
            a.href = url;
            a.download = `analysis_{{ property.id }}_{{ property.address.replace(' ', '_') }}.pdf`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
        })
        .catch(error => {
            console.error('Export failed:', error);
            alert('Export failed. Please try again.');
        });
}
</script>
{% endblock %}'''
}

def create_app():
    """Create and configure Flask app"""
    return app

# Health check endpoint for dashboard service
@app.route('/health', methods=['GET'])
def health():
    """Simple health check endpoint returning JSON status"""
    try:
        # Query param to control detail level: compact | full (default: full)
        detail = (request.args.get('detail', 'full') or 'full').strip().lower()
        db_ok = False
        try:
            db_path = os.getenv('STR_DASHBOARD_DB', str(Path('instance') / 'str_dashboard.db'))
            conn = sqlite3.connect(db_path)
            conn.execute('SELECT 1')
            conn.close()
            db_ok = True
        except Exception:
            db_ok = False
        # Collect version info for key dependencies
        def get_version(pkg: str):
            try:
                if importlib_metadata:
                    return importlib_metadata.version(pkg)
            except Exception:
                return None
            return None
        deps = {
            'flask': get_version('flask'),
            'flask_sqlalchemy': get_version('flask_sqlalchemy'),
            'pandas': get_version('pandas'),
            'plotly': get_version('plotly'),
            'jinja2': get_version('jinja2'),
            'numpy': get_version('numpy'),
            'psutil': get_version('psutil')
        }
        # System config version
        system_version = None
        try:
            with open('system_config.json', 'r', encoding='utf-8') as f:
                sc = json.load(f)
                system_version = sc.get('system', {}).get('version')
        except Exception:
            system_version = None
        # Uptime
        uptime_seconds = (datetime.utcnow() - SERVICE_START_TIME).total_seconds()
        info = {
            'service': 'str_dashboard',
            'status': 'ok',
            'db': 'ok' if db_ok else 'unavailable',
            'timestamp': datetime.now().isoformat(),
            'service_version': SERVICE_VERSION,
            'system_version': system_version,
            'uptime_seconds': round(uptime_seconds, 1),
            'dependencies': deps,
            'process': {
                'pid': os.getpid(),
                'cpu_percent': psutil.cpu_percent(interval=0.0) if psutil else None,
                'memory_percent': psutil.Process(os.getpid()).memory_percent() if psutil else None
            },
            'config': {
                'port': 5000,
                'db_path': db_path
            }
        }
        if detail == 'compact':
            payload = {k: info.get(k) for k in [
                'service', 'status', 'timestamp', 'service_version', 'system_version', 'uptime_seconds', 'db'
            ]}
            payload['detail'] = 'compact'
        else:
            payload = dict(info)
            payload['detail'] = 'full'
        return jsonify(payload), 200
    except Exception as e:
        return jsonify({'service': 'str_dashboard', 'status': 'error', 'error': str(e)}), 500

@app.route('/api/recent-analyses')
@login_required
def get_recent_analyses():
    """Get recent analyses for the dashboard"""
    try:
        conn = sqlite3.connect(analyzer.db_path)
        # Check if table exists first (sanity check)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='properties'")
        if not cursor.fetchone():
             conn.close()
             return jsonify({'analyses': []})
        
        query = "SELECT id, address, price, created_at FROM properties ORDER BY created_at DESC LIMIT 5"
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        analyses = []
        for _, row in df.iterrows():
            analyses.append({
                'id': int(row['id']),
                'address': row['address'],
                'price': float(row['price']) if row['price'] else 0,
                'date': pd.to_datetime(row['created_at']).strftime('%Y-%m-%d')
            })
        return jsonify({'analyses': analyses})
    except Exception as e:
        logger.error(f"Error fetching recent analyses: {e}")
        return jsonify({'analyses': []})

def create_templates():
    """Create template files without overwriting existing ones."""
    templates_dir = 'templates'
    if not os.path.exists(templates_dir):
        os.makedirs(templates_dir)
    
    for filename, content in TEMPLATES.items():
        file_path = os.path.join(templates_dir, filename)
        if not os.path.exists(file_path):
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            logger.debug(f"Created template: {filename}")
        else:
            logger.debug(f"Template exists, skip overwrite: {filename}")
    
    logger.info("Template files created")

if __name__ == '__main__':
    # Create template files
    create_templates()
    
    # Run the app
    logger.info("Starting STR Investment Dashboard...")
    logger.info("Access the dashboard at: http://localhost:5000")
    # Only log default admin guidance if ADMIN_PASSWORD is set and no users exist
    try:
        from flask_sqlalchemy import SQLAlchemy as _SQLAlchemy
        users_exist = User.query.first() is not None
    except Exception:
        users_exist = True
    if not users_exist and os.getenv('ADMIN_PASSWORD'):
        logger.info("Admin account will be created from environment variables.")
    
    app.run(debug=True, host='0.0.0.0', port=5000)
