from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
import os
from dotenv import load_dotenv   # ✅ tambahkan

from .config import DevelopmentConfig, ProductionConfig, TestingConfig, BaseConfig

# Extensions
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
mail = Mail()
limiter = Limiter(key_func=get_remote_address)
csrf = CSRFProtect()


def get_config_by_name(name: str):
    name = (name or '').lower()
    if name == 'production':
        return ProductionConfig
    if name == 'testing':
        return TestingConfig
    return DevelopmentConfig


def create_app(config_name=None):
    # ✅ Load .env agar DB_URI terbaca
    load_dotenv()

    config_name = config_name or os.environ.get('APP_ENV')
    config_obj = get_config_by_name(config_name)

    app = Flask(__name__, instance_relative_config=True)
    try:
        os.makedirs(app.instance_path, exist_ok=True)
    except Exception:
        pass

    # Apply base config
    app.config.from_object(config_obj)

    # Quick DB reachability check
    if app.config.get('SQLALCHEMY_DATABASE_URI'):
        try:
            from sqlalchemy import create_engine
            engine = create_engine(app.config['SQLALCHEMY_DATABASE_URI'])
            conn = engine.connect()
            conn.close()
            engine.dispose()
        except Exception as e:
            raise RuntimeError(
                f"Database connection test failed: {e}. "
                f"Current URI: {app.config['SQLALCHEMY_DATABASE_URI']}"
            )

    # Ensure upload folder exists
    os.makedirs(app.config.get('UPLOAD_FOLDER'), exist_ok=True)

    # Init extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)
    limiter.init_app(app)
    csrf.init_app(app)

    # Login manager config
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Silakan login untuk mengakses halaman ini.'

    # Register blueprints
    from .routes.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from .routes.core import bp as core_bp
    app.register_blueprint(core_bp)

    from .routes.dosen import bp as dosen_bp
    app.register_blueprint(dosen_bp, url_prefix='/dosen')

    from .routes.mahasiswa import bp as mahasiswa_bp
    app.register_blueprint(mahasiswa_bp, url_prefix='/mahasiswa')

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template('errors/500.html'), 500

    # Keep models import at the end
    from . import models  # noqa: E402, F401

    # User loader
    from .models import User
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return User.query.get(int(user_id))
        except Exception:
            return None

    # make `now` available to all templates
    from datetime import datetime
    @app.context_processor
    def inject_now():
        return {'now': datetime.utcnow()}

    # Custom filter timesince
    from datetime import datetime as dt

    def timesince(value, default="baru saja"):
        if not value:
            return default
        now = dt.utcnow()
        if isinstance(value, str):
            try:
                value = dt.fromisoformat(value)
            except Exception:
                return default
        diff = now - value
        periods = (
            (diff.days // 365, "tahun"),
            (diff.days // 30, "bulan"),
            (diff.days // 7, "minggu"),
            (diff.days, "hari"),
            (diff.seconds // 3600, "jam"),
            (diff.seconds // 60, "menit"),
            (diff.seconds, "detik"),
        )
        for period, unit in periods:
            if period > 0:
                return f"{period} {unit}"
        return default

    app.jinja_env.filters['timesince'] = timesince

    return app