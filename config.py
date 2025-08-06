# config.py - Configuration file for Credential Manager
import os
from datetime import timedelta


class Config:
    """Base configuration"""
    # Database
    SQLALCHEMY_DATABASE_URI = 'sqlite:///credentials.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # JWT Configuration
    JWT_SECRET_KEY = 'your-secret-key-change-in-production'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)

    # SMTP Configuration (leave empty to disable email features)
    SMTP_SERVER = ''  # e.g., 'smtp.gmail.com'
    SMTP_PORT = 587
    SMTP_USERNAME = ''  # e.g., 'your-email@gmail.com'
    SMTP_PASSWORD = ''  # e.g., 'your-app-password'
    SMTP_USE_TLS = True
    SMTP_FROM_EMAIL = 'noreply@company.com'

    # Security
    SECRET_KEY = 'dev-secret-key-change-in-production'
    CORS_ORIGINS = ['http://localhost:3000', 'http://localhost:5173']
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size

    # Application settings
    DEBUG = False
    TESTING = False

    # Admin settings
    DEFAULT_ADMIN_EMAIL = 'admin@local.com'
    DEFAULT_ADMIN_PASSWORD = '123456'


class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///dev_credentials.db'

    # Development JWT key
    JWT_SECRET_KEY = 'dev-jwt-secret-key'
    SECRET_KEY = 'dev-secret-key'


class ProductionConfig(Config):
    """Production configuration"""
    # Production database (PostgreSQL example)
    # SQLALCHEMY_DATABASE_URI = 'postgresql://user:password@localhost/credentials'

    # Strong keys for production (generate using secrets.token_urlsafe(32))
    JWT_SECRET_KEY = 'CHANGE-THIS-TO-A-STRONG-RANDOM-KEY-IN-PRODUCTION'
    SECRET_KEY = 'CHANGE-THIS-TO-A-STRONG-RANDOM-KEY-IN-PRODUCTION'

    # Security headers
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # SMTP Configuration for production
    SMTP_SERVER = 'smtp.gmail.com'
    SMTP_PORT = 587
    SMTP_USERNAME = 'your-production-email@gmail.com'
    SMTP_PASSWORD = 'your-app-specific-password'
    SMTP_USE_TLS = True
    SMTP_FROM_EMAIL = 'noreply@yourcompany.com'


class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///test_credentials.db'
    JWT_SECRET_KEY = 'test-jwt-secret-key'

    # Disable SMTP for tests
    SMTP_SERVER = ''


# Configuration dictionary
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}


# Helper function to get config
def get_config(config_name=None):
    """Get configuration object based on name or environment"""
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')
    return config.get(config_name, DevelopmentConfig)