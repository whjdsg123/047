from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from config import config

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
mail = Mail()

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)
    
    login_manager.login_view = 'auth.login'
    login_manager.login_message = '请先登录后再访问此页面。'
    
    from app.routes.main import main as main_blueprint
    app.register_blueprint(main_blueprint)
    
    from app.routes.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from app.routes.assets import assets as assets_blueprint
    app.register_blueprint(assets_blueprint, url_prefix='/assets')
    
    from app.routes.inventory import inventory as inventory_blueprint
    app.register_blueprint(inventory_blueprint, url_prefix='/inventory')
    
    from app.routes.locations import locations as locations_blueprint
    app.register_blueprint(locations_blueprint, url_prefix='/locations')
    
    from app.routes.logs import logs as logs_blueprint
    app.register_blueprint(logs_blueprint, url_prefix='/logs')
    
    from app.routes.api import api as api_blueprint
    app.register_blueprint(api_blueprint, url_prefix='/api')
    
    from app.routes.borrow import borrow as borrow_blueprint
    app.register_blueprint(borrow_blueprint)
    
    return app

from app import models
