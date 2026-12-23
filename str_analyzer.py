#!/usr/bin/env python3
"""
STR Investment Analyzer - Advanced Analytics Module

This module provides advanced analytics capabilities for the n8n STR workflow,
including machine learning models for property valuation, market trend analysis,
and risk assessment.

Author: STR Investment Team
Version: 1.0.0
Date: 2024-12-20
"""

import pandas as pd
import numpy as np
import requests
import json
import sqlite3
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, r2_score
import joblib
import warnings
warnings.filterwarnings('ignore')

try:
    from config.config_service import get_config
    from utils.logging_utils import get_logger
    cfg = get_config()
    logger = get_logger(__name__, level=cfg.logging.level, file_path=cfg.logging.file)
except Exception:
    # Safe fallback
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

@dataclass
class PropertyData:
    """Data class for property information"""
    address: str
    price: float
    bedrooms: int
    bathrooms: float
    sqft: int
    year_built: int
    property_type: str
    city: str
    state: str
    zip_code: str
    latitude: float = None
    longitude: float = None
    lot_size: float = None
    features: List[str] = None

@dataclass
class MarketData:
    """Data class for market analysis data"""
    avg_nightly_rate: float
    occupancy_rate: float
    competitor_count: int
    avg_rating: float
    seasonal_factors: Dict[str, float] = None
    market_trends: Dict[str, float] = None

class STRAnalyzer:
    """Main STR Investment Analyzer class"""
    
    def __init__(self, db_path: Optional[str] = None):
        # Resolve database path via unified config service with safe fallback
        if db_path is None:
            try:
                from config.config_service import get_config
                db_path = get_config().database_path
            except Exception:
                db_path = "data/str_data.db"
        self.db_path = db_path
        self.scaler = StandardScaler()
        self.revenue_model = None
        self.occupancy_model = None
        self.risk_model = None
        self._init_database()
        
    def _init_database(self):
        """Initialize SQLite database for storing property and market data"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create properties table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                address TEXT UNIQUE,
                price REAL,
                bedrooms INTEGER,
                bathrooms REAL,
                sqft INTEGER,
                year_built INTEGER,
                property_type TEXT,
                city TEXT,
                state TEXT,
                zip_code TEXT,
                latitude REAL,
                longitude REAL,
                lot_size REAL,
                features TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create market_data table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS market_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                city TEXT,
                state TEXT,
                avg_nightly_rate REAL,
                occupancy_rate REAL,
                competitor_count INTEGER,
                avg_rating REAL,
                seasonal_factors TEXT,
                market_trends TEXT,
                data_date DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create analysis_results table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER,
                predicted_revenue REAL,
                predicted_occupancy REAL,
                risk_score REAL,
                tax_benefits REAL,
                roi_estimate REAL,
                recommendation TEXT,
                confidence_score REAL,
                analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (property_id) REFERENCES properties (id)
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully")
    
    def store_property(self, property_data: PropertyData) -> int:
        """Store property data in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        features_json = json.dumps(property_data.features) if property_data.features else None
        
        cursor.execute("""
            INSERT OR REPLACE INTO properties 
            (address, price, bedrooms, bathrooms, sqft, year_built, property_type,
             city, state, zip_code, latitude, longitude, lot_size, features)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            property_data.address, property_data.price, property_data.bedrooms,
            property_data.bathrooms, property_data.sqft, property_data.year_built,
            property_data.property_type, property_data.city, property_data.state,
            property_data.zip_code, property_data.latitude, property_data.longitude,
            property_data.lot_size, features_json
        ))
        
        property_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"Property stored with ID: {property_id}")
        return property_id
    
    def store_market_data(self, city: str, state: str, market_data: MarketData):
        """Store market data in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        seasonal_json = json.dumps(market_data.seasonal_factors) if market_data.seasonal_factors else None
        trends_json = json.dumps(market_data.market_trends) if market_data.market_trends else None
        
        cursor.execute("""
            INSERT INTO market_data 
            (city, state, avg_nightly_rate, occupancy_rate, competitor_count,
             avg_rating, seasonal_factors, market_trends, data_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            city, state, market_data.avg_nightly_rate, market_data.occupancy_rate,
            market_data.competitor_count, market_data.avg_rating,
            seasonal_json, trends_json, datetime.now().date()
        ))
        
        conn.commit()
        conn.close()
        
        logger.info(f"Market data stored for {city}, {state}")
    
    def get_historical_data(self) -> pd.DataFrame:
        """Retrieve historical property and market data for model training"""
        conn = sqlite3.connect(self.db_path)
        
        query = """
            SELECT p.*, m.avg_nightly_rate, m.occupancy_rate, m.competitor_count,
                   m.avg_rating, ar.predicted_revenue, ar.predicted_occupancy,
                   ar.risk_score, ar.roi_estimate
            FROM properties p
            LEFT JOIN market_data m ON p.city = m.city AND p.state = m.state
            LEFT JOIN analysis_results ar ON p.id = ar.property_id
            WHERE m.data_date >= date('now', '-30 days')
        """
        
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        return df
    
    def prepare_features(self, property_data: PropertyData, market_data: MarketData) -> np.ndarray:
        """Prepare feature vector for machine learning models"""
        features = [
            property_data.price,
            property_data.bedrooms,
            property_data.bathrooms,
            property_data.sqft,
            2024 - property_data.year_built,  # Age of property
            market_data.avg_nightly_rate,
            market_data.occupancy_rate,
            market_data.competitor_count,
            market_data.avg_rating,
            property_data.lot_size or 0,
            len(property_data.features) if property_data.features else 0
        ]
        
        # Add location-based features (simplified)
        state_encoding = hash(property_data.state) % 100
        city_encoding = hash(property_data.city) % 100
        features.extend([state_encoding, city_encoding])
        
        # Add property type encoding
        property_type_encoding = {
            'single_family': 1, 'condo': 2, 'townhouse': 3, 
            'apartment': 4, 'other': 5
        }.get(property_data.property_type.lower(), 5)
        features.append(property_type_encoding)
        
        return np.array(features).reshape(1, -1)
    
    def train_models(self):
        """Train machine learning models using historical data"""
        logger.info("Starting model training...")
        
        df = self.get_historical_data()
        
        if len(df) < 10:
            logger.warning("Insufficient data for model training. Using default models.")
            self._create_default_models()
            return
        
        # Feature engineering to align training schema with prepare_features()
        # Compute property age
        df['property_age'] = (2024 - df['year_built']).clip(lower=0)
        
        # Derive features_count from JSON list in properties.features
        def _count_features(val):
            try:
                if pd.isna(val):
                    return 0
                parsed = json.loads(val) if isinstance(val, str) else val
                return len(parsed) if isinstance(parsed, list) else 0
            except Exception:
                return 0
        df['features_count'] = df.get('features', 0).apply(_count_features) if 'features' in df.columns else 0
        
        # Encodings for state, city, and property type
        df['state_encoding'] = df['state'].fillna('').apply(lambda s: hash(s) % 100)
        df['city_encoding'] = df['city'].fillna('').apply(lambda s: hash(s) % 100)
        
        _ptype_map = {
            'single_family': 1, 'condo': 2, 'townhouse': 3,
            'apartment': 4, 'other': 5
        }
        df['property_type_enc'] = df['property_type'].fillna('other').str.lower().map(_ptype_map).fillna(5)
        
        # Prepare features consistent with prepare_features() output
        feature_columns = [
            'price', 'bedrooms', 'bathrooms', 'sqft', 'property_age',
            'avg_nightly_rate', 'occupancy_rate', 'competitor_count', 'avg_rating',
            'lot_size', 'features_count', 'state_encoding', 'city_encoding', 'property_type_enc'
        ]
        
        # Fill missing values
        df[feature_columns] = df[feature_columns].fillna(df[feature_columns].median(numeric_only=True))
        
        X = df[feature_columns].values
        
        # Train revenue prediction model
        if 'predicted_revenue' in df.columns and df['predicted_revenue'].notna().sum() > 5:
            y_revenue = df['predicted_revenue'].fillna(df['predicted_revenue'].median())
            X_train, X_test, y_train, y_test = train_test_split(X, y_revenue, test_size=0.2, random_state=42)
            
            self.revenue_model = GradientBoostingRegressor(n_estimators=100, random_state=42)
            self.revenue_model.fit(X_train, y_train)
            
            # Evaluate model
            y_pred = self.revenue_model.predict(X_test)
            mae = mean_absolute_error(y_test, y_pred)
            r2 = r2_score(y_test, y_pred)
            logger.info(f"Revenue model - MAE: {mae:.2f}, R²: {r2:.3f}")
        
        # Train occupancy prediction model
        if 'predicted_occupancy' in df.columns and df['predicted_occupancy'].notna().sum() > 5:
            y_occupancy = df['predicted_occupancy'].fillna(df['predicted_occupancy'].median())
            X_train, X_test, y_train, y_test = train_test_split(X, y_occupancy, test_size=0.2, random_state=42)
            
            self.occupancy_model = RandomForestRegressor(n_estimators=100, random_state=42)
            self.occupancy_model.fit(X_train, y_train)
            
            # Evaluate model
            y_pred = self.occupancy_model.predict(X_test)
            mae = mean_absolute_error(y_test, y_pred)
            r2 = r2_score(y_test, y_pred)
            logger.info(f"Occupancy model - MAE: {mae:.2f}, R²: {r2:.3f}")
        
        # Save models
        self._save_models()
        logger.info("Model training completed")
    
    def _create_default_models(self):
        """Create default models when insufficient training data"""
        self.revenue_model = GradientBoostingRegressor(n_estimators=50, random_state=42)
        self.occupancy_model = RandomForestRegressor(n_estimators=50, random_state=42)
        
        # Create dummy training data aligned with prepare_features() (14 features)
        X_dummy = np.random.rand(20, 14)
        y_revenue_dummy = np.random.rand(20) * 100000 + 50000
        y_occupancy_dummy = np.random.rand(20) * 0.4 + 0.5
        
        self.revenue_model.fit(X_dummy, y_revenue_dummy)
        self.occupancy_model.fit(X_dummy, y_occupancy_dummy)
        
        logger.info("Default models created")
    
    def _save_models(self):
        """Save trained models to disk"""
        models_dir = 'models'
        try:
            import os
            if not os.path.exists(models_dir):
                os.makedirs(models_dir, exist_ok=True)
        except Exception:
            models_dir = '.'
        if self.revenue_model:
            joblib.dump(self.revenue_model, f'{models_dir}/revenue_model.pkl')
        if self.occupancy_model:
            joblib.dump(self.occupancy_model, f'{models_dir}/occupancy_model.pkl')
        if self.risk_model:
            joblib.dump(self.risk_model, f'{models_dir}/risk_model.pkl')
        
        logger.info("Models saved to disk")
    
    def load_models(self):
        """Load trained models from disk"""
        models_dir = 'models'
        revenue_path = f'{models_dir}/revenue_model.pkl'
        occupancy_path = f'{models_dir}/occupancy_model.pkl'
        try:
            self.revenue_model = joblib.load(revenue_path)
            self.occupancy_model = joblib.load(occupancy_path)
            try:
                expected = 14
                actual_rev = getattr(self.revenue_model, 'n_features_in_', expected)
                actual_occ = getattr(self.occupancy_model, 'n_features_in_', expected)
                if actual_rev != expected or actual_occ != expected:
                    self._create_default_models()
                    self._save_models()
            except Exception:
                pass
            logger.info("Models loaded successfully")
        except FileNotFoundError:
            logger.warning("Model files not found. Training new models...")
            self.train_models()
    
    def predict_revenue(self, property_data: PropertyData, market_data: MarketData) -> float:
        """Predict annual revenue for a property"""
        if not self.revenue_model:
            self.load_models()
        
        features = self.prepare_features(property_data, market_data)
        
        # Use simplified calculation if model not available
        if not self.revenue_model:
            estimated_nightly = market_data.avg_nightly_rate * 1.1  # 10% premium
            estimated_occupancy = market_data.occupancy_rate * 0.9  # Conservative estimate
            return estimated_nightly * estimated_occupancy * 365
        
        try:
            prediction = self.revenue_model.predict(features)[0]
            return max(0, prediction)  # Ensure non-negative
        except Exception as e:
            logger.error(f"Revenue prediction error: {e}")
            # Fallback calculation
            return market_data.avg_nightly_rate * market_data.occupancy_rate * 365
    
    def predict_occupancy(self, property_data: PropertyData, market_data: MarketData) -> float:
        """Predict occupancy rate for a property"""
        if not self.occupancy_model:
            self.load_models()
        
        features = self.prepare_features(property_data, market_data)
        
        # Use market average if model not available
        if not self.occupancy_model:
            return market_data.occupancy_rate * 0.9  # Conservative estimate
        
        try:
            prediction = self.occupancy_model.predict(features)[0]
            return max(0.1, min(1.0, prediction))  # Clamp between 10% and 100%
        except Exception as e:
            logger.error(f"Occupancy prediction error: {e}")
            return market_data.occupancy_rate * 0.9
    
    def calculate_tax_benefits(self, property_data: PropertyData) -> Dict[str, float]:
        """Calculate tax benefits for STR investment"""
        purchase_price = property_data.price if property_data.price > 0 else 100000  # Default to avoid issues
        
        # Estimate building vs land value (typically 80/20 split)
        building_value = purchase_price * 0.8
        land_value = purchase_price * 0.2
        
        # Standard depreciation (27.5 years for residential)
        annual_depreciation = building_value / 27.5
        
        # Cost segregation potential (30% of building value eligible for accelerated depreciation)
        cost_seg_eligible = building_value * 0.3
        bonus_depreciation = cost_seg_eligible * 0.8  # 80% bonus depreciation
        
        # First year total depreciation
        first_year_depreciation = annual_depreciation + bonus_depreciation
        
        # Estimate tax savings (assuming 37% federal + 13.3% CA = 50.3% marginal rate)
        tax_rate = 0.503
        
        return {
            'building_value': building_value,
            'land_value': land_value,
            'annual_depreciation': annual_depreciation,
            'first_year_depreciation': first_year_depreciation,
            'bonus_depreciation': bonus_depreciation,
            'estimated_tax_savings': first_year_depreciation * tax_rate
        }
    
    def calculate_roi_metrics(self, property_data: PropertyData, market_data: MarketData) -> Dict[str, float]:
        """Calculate comprehensive ROI metrics"""
        # Revenue predictions
        annual_revenue = self.predict_revenue(property_data, market_data)
        occupancy_rate = self.predict_occupancy(property_data, market_data)
        
        # Expense estimates
        purchase_price = property_data.price if property_data.price > 0 else 100000  # Default to avoid zero
        down_payment = purchase_price * 0.2  # 20% down
        loan_amount = purchase_price * 0.8
        
        # Annual expenses
        mortgage_payment = loan_amount * 0.06  # 6% interest rate approximation
        property_tax = purchase_price * 0.015  # 1.5% property tax
        insurance = purchase_price * 0.005  # 0.5% insurance
        maintenance = annual_revenue * 0.15  # 15% of revenue
        management = annual_revenue * 0.10  # 10% management fee
        utilities = 6000  # Annual utilities
        supplies = 3000  # Cleaning supplies, amenities
        
        total_expenses = (mortgage_payment + property_tax + insurance + 
                         maintenance + management + utilities + supplies)
        
        net_operating_income = annual_revenue - total_expenses
        
        # Tax benefits
        tax_benefits = self.calculate_tax_benefits(property_data)
        
        # ROI calculations
        cash_on_cash_roi = (net_operating_income / down_payment) * 100 if down_payment > 0 else 0
        
        # Total return including tax benefits
        total_annual_benefit = net_operating_income + tax_benefits['estimated_tax_savings']
        total_roi = (total_annual_benefit / down_payment) * 100 if down_payment > 0 else 0
        
        # Break-even occupancy calculation - protect against division by zero
        nightly_rate = market_data.avg_nightly_rate if market_data.avg_nightly_rate > 0 else 1
        break_even_occ = (total_expenses / (nightly_rate * 365)) * 100
        
        return {
            'annual_revenue': annual_revenue,
            'total_expenses': total_expenses,
            'net_operating_income': net_operating_income,
            'cash_on_cash_roi': cash_on_cash_roi,
            'total_roi_with_tax_benefits': total_roi,
            'down_payment_required': down_payment,
            'estimated_occupancy': occupancy_rate,
            'break_even_occupancy': break_even_occ
        }
    
    def assess_risk(self, property_data: PropertyData, market_data: MarketData) -> Dict[str, float]:
        """Assess investment risk factors"""
        risk_factors = {
            'market_saturation': min(market_data.competitor_count / 50, 1.0),  # Normalize to 0-1
            'property_age': min((2024 - property_data.year_built) / 100, 1.0),
            'price_volatility': 0.3,  # Placeholder - would need historical price data
            'regulatory_risk': 0.2,  # Placeholder - would need local regulation data
            'seasonal_risk': 0.4 if market_data.occupancy_rate < 0.6 else 0.2
        }
        
        # Calculate overall risk score (0-1, where 1 is highest risk)
        overall_risk = np.mean(list(risk_factors.values()))
        
        risk_factors['overall_risk_score'] = overall_risk
        risk_factors['risk_level'] = (
            'Low' if overall_risk < 0.3 else
            'Medium' if overall_risk < 0.6 else
            'High'
        )
        
        return risk_factors
    
    def generate_comprehensive_analysis(self, property_data: PropertyData, market_data: MarketData) -> Dict:
        """Generate comprehensive investment analysis"""
        logger.info(f"Analyzing property: {property_data.address}")
        
        # Store data
        property_id = self.store_property(property_data)
        self.store_market_data(property_data.city, property_data.state, market_data)
        
        # Calculate metrics
        roi_metrics = self.calculate_roi_metrics(property_data, market_data)
        tax_benefits = self.calculate_tax_benefits(property_data)
        risk_assessment = self.assess_risk(property_data, market_data)
        
        # Generate recommendation
        overall_score = self._calculate_overall_score(roi_metrics, tax_benefits, risk_assessment)
        recommendation = self._generate_recommendation(overall_score, roi_metrics, risk_assessment)
        
        # Store analysis results
        self._store_analysis_results(property_id, roi_metrics, tax_benefits, risk_assessment, overall_score, recommendation)
        
        analysis_result = {
            'property_data': property_data.__dict__,
            'market_data': market_data.__dict__,
            'roi_metrics': roi_metrics,
            'tax_benefits': tax_benefits,
            'risk_assessment': risk_assessment,
            'overall_score': overall_score,
            'recommendation': recommendation,
            'analysis_timestamp': datetime.now().isoformat()
        }
        
        logger.info(f"Analysis completed. Overall score: {overall_score:.1f}/10")
        return analysis_result
    
    def _calculate_overall_score(self, roi_metrics: Dict, tax_benefits: Dict, risk_assessment: Dict) -> float:
        """Calculate overall investment score (1-10)"""
        # Revenue score (0-3 points)
        revenue_score = min(roi_metrics['cash_on_cash_roi'] / 10, 3.0)
        
        # Tax benefits score (0-3 points)
        tax_score = min(tax_benefits['estimated_tax_savings'] / 100000, 3.0)
        
        # Risk score (0-2 points, inverted)
        risk_score = 2.0 * (1 - risk_assessment['overall_risk_score'])
        
        # Market score (0-2 points)
        market_score = min(roi_metrics['estimated_occupancy'] * 2, 2.0)
        
        total_score = revenue_score + tax_score + risk_score + market_score
        return min(total_score, 10.0)
    
    def _generate_recommendation(self, overall_score: float, roi_metrics: Dict, risk_assessment: Dict) -> str:
        """Generate investment recommendation"""
        if overall_score >= 8.0 and risk_assessment['overall_risk_score'] < 0.4:
            return "Strong Buy - Excellent investment opportunity with high returns and low risk"
        elif overall_score >= 6.5 and roi_metrics['cash_on_cash_roi'] > 8:
            return "Buy - Good investment with solid returns"
        elif overall_score >= 5.0:
            return "Consider - Moderate opportunity, conduct additional due diligence"
        elif overall_score >= 3.0:
            return "Caution - Below average opportunity, high risk or low returns"
        else:
            return "Avoid - Poor investment opportunity"
    
    def _store_analysis_results(self, property_id: int, roi_metrics: Dict, tax_benefits: Dict, 
                               risk_assessment: Dict, overall_score: float, recommendation: str):
        """Store analysis results in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO analysis_results 
            (property_id, predicted_revenue, predicted_occupancy, risk_score,
             tax_benefits, roi_estimate, recommendation, confidence_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            property_id,
            roi_metrics['annual_revenue'],
            roi_metrics['estimated_occupancy'],
            risk_assessment['overall_risk_score'],
            tax_benefits['estimated_tax_savings'],
            roi_metrics['total_roi_with_tax_benefits'],
            recommendation,
            overall_score
        ))
        
        conn.commit()
        conn.close()

def main():
    """Main function for testing the analyzer"""
    analyzer = STRAnalyzer()
    
    # Example property data
    property_data = PropertyData(
        address="123 Main St, San Francisco, CA 94102",
        price=1500000,
        bedrooms=3,
        bathrooms=2.5,
        sqft=1800,
        year_built=1995,
        property_type="single_family",
        city="San Francisco",
        state="CA",
        zip_code="94102",
        features=["ocean_view", "deck", "fireplace"]
    )
    
    # Example market data
    market_data = MarketData(
        avg_nightly_rate=350,
        occupancy_rate=0.75,
        competitor_count=25,
        avg_rating=4.3
    )
    
    # Generate analysis
    result = analyzer.generate_comprehensive_analysis(property_data, market_data)
    
    # Print results
    print("\n" + "="*50)
    print("STR INVESTMENT ANALYSIS RESULTS")
    print("="*50)
    print(f"Property: {property_data.address}")
    print(f"Overall Score: {result['overall_score']:.1f}/10")
    print(f"Recommendation: {result['recommendation']}")
    print(f"\nROI Metrics:")
    for key, value in result['roi_metrics'].items():
        if isinstance(value, float):
            print(f"  {key}: {value:,.2f}")
    print(f"\nTax Benefits:")
    for key, value in result['tax_benefits'].items():
        if isinstance(value, float):
            print(f"  {key}: ${value:,.2f}")
    print("="*50)

if __name__ == "__main__":
    main()
