from flask import Flask
from .extensions import db, csrf
from config import Config
from datetime import timedelta

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    
    db.init_app(app)
    csrf.init_app(app)
    from .routes import main
    from .admin.routes import admin

    app.register_blueprint(main)
    app.register_blueprint(admin, url_prefix='/admin')

    @app.errorhandler(413)
    def too_large(e):
        return "the file is too big. choose a smaller photo", 413

    @app.context_processor
    def inject_shop():
        return {"shop_name": app.config["SHOP_NAME"], "accent_color": app.config["ACCENT_COLOR"],
        "background_color": app.config["BACKGROUND_COLOR"], "shop_description": app.config["SHOP_DESCRIPTION"]}
    @app.template_filter('localtime')
    def localtime(dt):
        return (dt + timedelta(hours=1)).strftime('%d/%m/%Y %H:%M') if dt else ''
   

    with app.app_context():
        from . import models
        db.create_all()

    return app
