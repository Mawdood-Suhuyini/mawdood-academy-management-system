
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    DB_SSL_CA = os.getenv("DB_SSL_CA")

    ENABLE_DATABASE_MANAGER = (
            os.getenv("ENABLE_DATABASE_MANAGER", "false").lower() == "true"
    )

    if DB_SSL_CA:
        SQLALCHEMY_ENGINE_OPTIONS = {
            "connect_args": {
                "ssl_ca": os.path.join(BASE_DIR, DB_SSL_CA),
                "ssl_verify_cert": True,
                "ssl_verify_identity": True
            }
        }
