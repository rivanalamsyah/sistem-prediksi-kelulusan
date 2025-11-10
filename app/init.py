from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from app.config import Config

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
mail = Mail()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)

    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Silakan login untuk mengakses halaman ini.'

    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from app.routes.core import bp as core_bp
    app.register_blueprint(core_bp)

    from app.routes.dosen import bp as dosen_bp
    app.register_blueprint(dosen_bp, url_prefix='/dosen')

    from app.routes.mahasiswa import bp as mahasiswa_bp
    app.register_blueprint(mahasiswa_bp, url_prefix='/m')

    return app

from app import models