"""Test settings: SQLite, in-memory cache and mail so the suite needs no external services."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-use-0123456789")
os.environ.setdefault("DEBUG", "True")
from .settings import *  # noqa: E402,F401,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = "/tmp/hakio-test-media"
REFRESH_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]
# Generous limits by default; rate-limit tests tighten specific scopes explicitly.
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {k: "10000/minute" for k in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]}}
PRIVATE_MEDIA_ROOT = "/tmp/hakio-test-private"
PAYMENT_PROVIDER_CLASSES = ["tests.fake_provider.FakeProvider"]  # TEST ONLY: simulated provider, never present in production config
ENABLE_TEST_PAYMENT_WEBHOOK = True
AI_CLIENT_CLASS = "tests.fake_ai.FakeAI"  # TEST ONLY: canned answers, no network
AI_ALLOW_EVIDENCE_PROCESSING = True
MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP = False
