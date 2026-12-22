"""A-Z Household Services."""

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import engine_options, load_config
from .extensions import csrf, db, login_manager


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder="../public/static", static_url_path="/static")
    app.config.from_mapping(load_config(app.instance_path))
    if overrides:
        app.config.update(overrides)
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = overrides.get(
            "SQLALCHEMY_ENGINE_OPTIONS", engine_options(app.config["SQLALCHEMY_DATABASE_URI"])
        )
    if app.config["PRODUCTION"]:
        # The host's proxy sits in front of the app and reports the visitor's address.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Sign in to continue."
    login_manager.login_message_category = "info"

    from . import access, cli, web  # noqa: F401
    from .blueprints import (
        admin,
        api,
        auth,
        customer,
        maintenance,
        notifications,
        professional,
        public,
    )

    for module in (public, auth, customer, professional, admin, notifications, api, maintenance):
        app.register_blueprint(module.bp)
    cli.register(app)
    web.register(app)
    return app
