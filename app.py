import os

from flask import Flask, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect
from flask_wtf.csrf import CSRFError

from auth import auth_bp, current_user
from config import Config, IS_VERCEL
from database import init_app as init_database, init_db
from duties import duties_bp
from faculty import faculty_bp
from hod import hod_bp
from reports import reports_bp
from timetable import timetable_bp
from workload import workload_bp


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=not IS_VERCEL)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if not IS_VERCEL:
        os.makedirs(app.instance_path, exist_ok=True)

    CSRFProtect(app)
    init_database(app)

    if not os.path.isfile(app.config["DATABASE_PATH"]):
        init_db(app.config["DATABASE_PATH"])

    app.register_blueprint(auth_bp)
    app.register_blueprint(hod_bp)
    app.register_blueprint(faculty_bp)
    app.register_blueprint(workload_bp)
    app.register_blueprint(timetable_bp)
    app.register_blueprint(duties_bp)
    app.register_blueprint(reports_bp)

    @app.context_processor
    def inject_user():
        return {"current_user": current_user}

    @app.before_request
    def ensure_initialized_database():
        if request.endpoint != "static" and not os.path.isfile(
            app.config["DATABASE_PATH"]
        ):
            init_db(app.config["DATABASE_PATH"])
        return None

    @app.get("/")
    def index():
        return redirect(url_for("auth.login"))

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(400)
    def bad_request(_error):
        return render_template("errors/400.html"), 400

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return render_template("errors/400.html"), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("errors/500.html"), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=app.config["DEBUG"],
    )
