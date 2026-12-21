
from flask import Flask

from config import Config
from app.extensions import db, migrate, login_manager, csrf, mail

from app.routes.users import users_bp
from app.routes.academic import academic_bp
from app.routes.classes import classes_bp
from app.routes.subjects import subjects_bp
from app.routes.students import students_bp
from app.routes.promotions import promotions_bp
from app.routes.attendance import attendance_bp
from app.routes.holidays import holidays_bp
from app.routes.results import results_bp
from app.routes.reports import reports_bp
from app.routes.fees import fees_bp
from app.routes.bece import bece_bp
from app.routes.database_manager import database_manager_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"
    login_manager.session_protection = "basic"

    from app import models

    from app.routes.home import home_bp
    from app.routes.auth import auth_bp

    app.register_blueprint(home_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(academic_bp)
    app.register_blueprint(classes_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(promotions_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(holidays_bp)
    app.register_blueprint(results_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(fees_bp)
    app.register_blueprint(bece_bp)
    app.register_blueprint(database_manager_bp)

    return app
