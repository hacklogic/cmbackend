# config_prod.py - Production configuration (add to .gitignore)
# This file should NOT be committed to version control
from config import ProductionConfig as BaseProductionConfig


class ProductionConfig(BaseProductionConfig):
    """Production configuration with real credentials"""

    # Database - Use your actual database credentials
    SQLALCHEMY_DATABASE_URI = 'postgresql://credmanager:YourRealDBPassword123@db.company.local/credentials_prod'

    # Security Keys - Generate new ones for production!
    # python -c "import secrets; print(secrets.token_urlsafe(32))"
    JWT_SECRET_KEY = 'YOUR_REAL_JWT_SECRET_KEY_HERE_CHANGE_ME'
    SECRET_KEY = 'YOUR_REAL_SECRET_KEY_HERE_CHANGE_ME'

    # SMTP Configuration - Your actual email server
    SMTP_SERVER = 'smtp.company.com'
    SMTP_PORT = 587
    SMTP_USERNAME = 'credentials@company.com'
    SMTP_PASSWORD = 'YourRealSMTPPassword'
    SMTP_FROM_EMAIL = 'noreply@company.com'

    # Override default admin
    DEFAULT_ADMIN_EMAIL = 'admin@company.com'
    DEFAULT_ADMIN_PASSWORD = 'ChangeThisImmediately123!'

    # Additional production settings
    SQLALCHEMY_POOL_SIZE = 10
    SQLALCHEMY_POOL_RECYCLE = 300
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

# Example: How to use this in production
# In your production app.py or wsgi.py:
#
# from config_prod import ProductionConfig
# app.config.from_object(ProductionConfig)

# .gitignore entry:
# config_prod.py
# config_production.py
# *_prod.py