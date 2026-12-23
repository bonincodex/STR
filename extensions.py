"""
STR Investment System - Extensions Module
Centralizes Flask extension initialization for modular architecture.

This module provides:
- Flask-WTF (CSRF protection)
- Flask-Limiter (Rate limiting)
- Flask-Caching (Redis caching)
- Sentry SDK (Error monitoring)
- JWT Authentication
- Audit Logging
"""

import os
import logging
from datetime import datetime, timedelta
from functools import wraps

# Flask Extensions
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_caching import Cache

# JWT
import jwt
from werkzeug.security import generate_password_hash, check_password_hash

# Initialize extensions (will be bound to app later)
csrf = CSRFProtect()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)
cache = Cache()

# Sentry initialization
def init_sentry(app):
    """Initialize Sentry error monitoring"""
    sentry_dsn = os.getenv('SENTRY_DSN')
    if sentry_dsn:
        try:
            import sentry_sdk
            from sentry_sdk.integrations.flask import FlaskIntegration
            
            sentry_sdk.init(
                dsn=sentry_dsn,
                integrations=[FlaskIntegration()],
                traces_sample_rate=0.1,
                profiles_sample_rate=0.1,
                environment=os.getenv('FLASK_ENV', 'development'),
                release=os.getenv('APP_VERSION', '4.0.0')
            )
            app.logger.info("Sentry error monitoring initialized")
            return True
        except ImportError:
            app.logger.warning("Sentry SDK not installed")
    return False


# JWT Token Management
JWT_SECRET = os.getenv('JWT_SECRET_KEY', 'str-investment-jwt-secret-change-in-production')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24


def generate_jwt_token(user_id: int, username: str) -> str:
    """Generate JWT token for API authentication"""
    payload = {
        'user_id': user_id,
        'username': username,
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_jwt_token(token: str) -> dict:
    """Decode and validate JWT token"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return {'error': 'Token has expired'}
    except jwt.InvalidTokenError:
        return {'error': 'Invalid token'}


def jwt_required(f):
    """Decorator to require JWT authentication for API endpoints"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import request, jsonify
        
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return jsonify({'error': 'Missing authorization header'}), 401
        
        try:
            token_type, token = auth_header.split(' ')
            if token_type.lower() != 'bearer':
                return jsonify({'error': 'Invalid token type'}), 401
        except ValueError:
            return jsonify({'error': 'Invalid authorization header format'}), 401
        
        payload = decode_jwt_token(token)
        if 'error' in payload:
            return jsonify({'error': payload['error']}), 401
        
        # Attach user info to request
        request.jwt_payload = payload
        return f(*args, **kwargs)
    
    return decorated_function


# Audit Logging
class AuditLogger:
    """Audit logging for security-sensitive operations"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or os.getenv('AUDIT_LOG_PATH', 'data/audit.log')
        self.logger = logging.getLogger('audit')
        self._setup_logger()
    
    def _setup_logger(self):
        """Configure audit logger with file handler"""
        if not self.logger.handlers:
            handler = logging.FileHandler(self.db_path)
            handler.setLevel(logging.INFO)
            formatter = logging.Formatter(
                '%(asctime)s | %(levelname)s | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
    
    def log(self, event_type: str, user_id: int, details: dict, ip_address: str = None):
        """Log an audit event"""
        message = f"EVENT={event_type} | USER={user_id} | IP={ip_address} | DETAILS={details}"
        self.logger.info(message)
    
    def log_login(self, user_id: int, username: str, success: bool, ip_address: str):
        """Log login attempt"""
        self.log(
            'LOGIN_SUCCESS' if success else 'LOGIN_FAILURE',
            user_id or 0,
            {'username': username, 'success': success},
            ip_address
        )
    
    def log_data_access(self, user_id: int, resource: str, action: str, ip_address: str):
        """Log data access"""
        self.log('DATA_ACCESS', user_id, {'resource': resource, 'action': action}, ip_address)
    
    def log_admin_action(self, user_id: int, action: str, target: str, ip_address: str):
        """Log administrative action"""
        self.log('ADMIN_ACTION', user_id, {'action': action, 'target': target}, ip_address)


# Password Policy
class PasswordPolicy:
    """Password complexity requirements"""
    
    MIN_LENGTH = 8
    REQUIRE_UPPERCASE = True
    REQUIRE_LOWERCASE = True
    REQUIRE_DIGIT = True
    REQUIRE_SPECIAL = True
    SPECIAL_CHARS = "!@#$%^&*()_+-=[]{}|;:,.<>?"
    
    @classmethod
    def validate(cls, password: str) -> tuple:
        """Validate password against policy. Returns (is_valid, error_message)"""
        errors = []
        
        if len(password) < cls.MIN_LENGTH:
            errors.append(f"Password must be at least {cls.MIN_LENGTH} characters")
        
        if cls.REQUIRE_UPPERCASE and not any(c.isupper() for c in password):
            errors.append("Password must contain at least one uppercase letter")
        
        if cls.REQUIRE_LOWERCASE and not any(c.islower() for c in password):
            errors.append("Password must contain at least one lowercase letter")
        
        if cls.REQUIRE_DIGIT and not any(c.isdigit() for c in password):
            errors.append("Password must contain at least one digit")
        
        if cls.REQUIRE_SPECIAL and not any(c in cls.SPECIAL_CHARS for c in password):
            errors.append(f"Password must contain at least one special character ({cls.SPECIAL_CHARS})")
        
        return (len(errors) == 0, errors)


# Initialize all extensions with Flask app
def init_extensions(app):
    """Initialize all Flask extensions with the application"""
    
    # CSRF Protection
    csrf.init_app(app)
    app.logger.info("CSRF protection enabled")
    
    # Rate Limiting
    limiter.init_app(app)
    app.logger.info("Rate limiting enabled")
    
    # Caching
    cache_config = {
        'CACHE_TYPE': os.getenv('CACHE_TYPE', 'simple'),
        'CACHE_DEFAULT_TIMEOUT': 300
    }
    
    # Use Redis if available
    redis_url = os.getenv('REDIS_URL')
    if redis_url:
        cache_config.update({
            'CACHE_TYPE': 'redis',
            'CACHE_REDIS_URL': redis_url
        })
        app.logger.info("Redis caching enabled")
    
    cache.init_app(app, config=cache_config)
    
    # Sentry
    init_sentry(app)
    
    return True


# Audit logger singleton
audit_logger = AuditLogger()
