from .routes import main
from .admin.routes import admin

app.register_blueprint(main)
app.register_blueprint(admin, url_prefix='/admin')
