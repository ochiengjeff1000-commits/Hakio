"""Same as settings_test but on real PostgreSQL (DATABASE_URL)."""
from .settings_test import *  # noqa
import environ
DATABASES = {"default": environ.Env().db("DATABASE_URL")}
