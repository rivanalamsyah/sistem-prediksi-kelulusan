import os
from dotenv import load_dotenv

load_dotenv()


class BaseConfig:
    """Base configuration with sensible defaults for development/testing."""
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key'
    # Use MySQL exclusively
    SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:@localhost/prediksi_kelulusan'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAIL_SERVER = os.environ.get('MAIL_SERVER')
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() in ['true', 'on', '1']
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    APP_ENV = os.environ.get('APP_ENV') or 'development'
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER') or os.path.join(os.getcwd(), 'uploads')
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH') or 5 * 1024 * 1024)  # 5MB
    UPLOAD_EXTENSIONS = {'.xlsx', '.csv'}
    # Rate limit defaults (can be overridden per env)
    RATELIMIT_DEFAULT = "200 per day;50 per hour"
    RATELIMIT_STORAGE_URL = os.environ.get('RATELIMIT_STORAGE_URL') or 'memory://'


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    RATELIMIT_DEFAULT = "200 per day;50 per hour"


class TestingConfig(BaseConfig):
    TESTING = True
    # Use a separate MySQL database for tests
    SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:@localhost/prediksi_kelulusan'
    RATELIMIT_ENABLED = False


class ProductionConfig(BaseConfig):
    DEBUG = False
    # In production SECRET_KEY must be set
    SECRET_KEY = os.environ.get('SECRET_KEY')
    if not SECRET_KEY:
        raise RuntimeError('SECRET_KEY must be set in production')
