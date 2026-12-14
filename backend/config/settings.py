"""HAKIO Django settings. All secrets and environment-specific values come from env vars."""
from datetime import timedelta
from pathlib import Path

import environ
from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
    NUM_PROXIES=(int, 0),
)
environ.Env.read_env(BASE_DIR / ".env")

DEBUG = env("DEBUG")
SECRET_KEY = env("SECRET_KEY", default="insecure-dev-key-change-me" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be set (see .env.example).")
if not DEBUG and SECRET_KEY.startswith("insecure"):
    raise RuntimeError("Refusing to start with an insecure SECRET_KEY while DEBUG is off.")

ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
SITE_NAME = "HAKIO"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "apps.common",
    "apps.accounts",
    "apps.authentication",
    "apps.audit",
    "apps.notifications",
    "apps.access",
    "apps.organizations",
    "apps.verification",
    "apps.products",
    "apps.lifecycle",
    "apps.trust",
    "apps.marketplace",
    "apps.payments",
    "apps.ai",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]


# --- Database: SQLite locally, PostgreSQL in production ---------------------
if env("DATABASE_URL", default=""):
    DATABASES = {
        "default": env.db("DATABASE_URL")
    }
    DATABASES["default"]["CONN_MAX_AGE"] = 60
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Database cache so rate limits are shared between gunicorn workers (no Redis needed).
# Run `python manage.py createcachetable` once. Switch to Redis later via CACHE_URL.
CACHES = {"default": env.cache("CACHE_URL", default="dbcache://hakio_cache")}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))  # public files only (avatars, listing photos)
# Evidence, receipts and other sensitive uploads. NEVER mapped to a public URL; served only through authorised API views.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media")))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = 3 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 3 * 1024 * 1024

# --- Email (cPanel SMTP by default; swappable provider) ---------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=15)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="HAKIO <no-reply@YOURDOMAIN.com>")
RESEND_API_KEY = env("RESEND_API_KEY", default="")
# Dotted path of the provider class that actually sends mail. To move to SendGrid/SES/Postmark
# later, add a class implementing BaseEmailProvider and change this one variable.
EMAIL_PROVIDER = env(
    "EMAIL_PROVIDER",
    default="apps.notifications.providers.ResendEmailProvider",
)

# --- OTP policy --------------------------------------------------------------
OTP_TTL_MINUTES = env.int("OTP_TTL_MINUTES", default=10)
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_ISSUES_PER_HOUR = 6
PASSWORD_RESET_TOKEN_MINUTES = 15

# --- Auth tokens -------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("ACCESS_TOKEN_MINUTES", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("REFRESH_TOKEN_DAYS", default=14)),
    "ROTATE_REFRESH_TOKENS": False,  # rotation is handled by apps.authentication.services (session-bound)
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "AUTH_HEADER_TYPES": ("Bearer",),
}
REFRESH_COOKIE_NAME = "hakio_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = env.bool("REFRESH_COOKIE_SECURE", default=not DEBUG)
REFRESH_COOKIE_SAMESITE = env("REFRESH_COOKIE_SAMESITE", default="Lax")
REFRESH_COOKIE_DOMAIN = env("REFRESH_COOKIE_DOMAIN", default=None)
LOGIN_MAX_FAILURES_PER_IDENTIFIER = 5
LOGIN_MAX_FAILURES_PER_IP = 30
LOGIN_LOCKOUT_MINUTES = 15

# --- Legal document versions recorded with each consent ----------------------
LEGAL_VERSIONS = {"TERMS": "2026-01", "PRIVACY": "2026-01", "ORGANIZATION_TERMS": "2026-01"}

# --- DRF ---------------------------------------------------------------------
NUM_PROXIES = env("NUM_PROXIES")
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.authentication.authentication.SessionBoundJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "register": "10/hour",
        "login": "30/minute",
        "otp_verify": "20/minute",
        "otp_resend": "10/hour",
        "password_reset": "10/hour",
        "sensitive": "20/hour",
        "product_register": "40/hour",
        "evidence_upload": "60/hour",
        "report_create": "20/hour",
        "public_lookup": "120/minute",
        "marketplace_write": "120/hour",
        "message_send": "60/hour",
        "message_read": "4000/hour",
        "payment_create": "20/hour",
        "ai_public": "12/minute",
        "ai_user": "40/hour",
        "ai_staff": "150/hour",
        "i18n_generate": "6/hour",
    },
    "NUM_PROXIES": NUM_PROXIES or None,
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "HAKIO API",
    "DESCRIPTION": "Registration, authentication and account management foundation for HAKIO.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {"VerificationStatusEnum": "apps.organizations.models.VerificationStatus.choices"},
    "COMPONENT_SPLIT_REQUEST": True,
}

# --- CORS / security ---------------------------------------------------------
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    *default_headers,
    "x-hakio-client",
]
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

# --- Product / marketplace policy ------------------------------------------------
FREE_ORG_PRODUCT_LIMIT = env.int("FREE_ORG_PRODUCT_LIMIT", default=25)   # org-owned products without an active plan
TRANSFER_EXPIRY_DAYS = env.int("TRANSFER_EXPIRY_DAYS", default=7)
MARKETPLACE_CURRENCIES = env.list("MARKETPLACE_CURRENCIES", default=["KES", "USD", "EUR", "GBP", "UGX", "TZS", "NGN", "ZAR"])
# Require staff-verified product identity before a listing can go live (default: off, badges show the status).
LISTING_REQUIRES_VERIFIED_IDENTITY = env.bool("LISTING_REQUIRES_VERIFIED_IDENTITY", default=False)
# Prevent unverified ownership claims from being sold or transferred through HAKIO.
MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP = env.bool("MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP", default=True)
# Pay-through-HAKIO for marketplace orders would mean HAKIO receives buyers' money. Leave False unless you hold the
# licence/partner arrangement described in documentation/PAYMENTS.md. Default flow: buyer pays seller directly.
MARKETPLACE_ONPLATFORM_PAYMENTS = env.bool("MARKETPLACE_ONPLATFORM_PAYMENTS", default=False)

# --- Payment providers (all optional; a provider is enabled only when its credentials are present) -------------
PUBLIC_API_URL = env("PUBLIC_API_URL", default="")  # e.g. https://app.YOURDOMAIN.com  (used to build provider callback URLs)
PAYMENT_PROVIDER_CLASSES = env.list("PAYMENT_PROVIDER_CLASSES", default=[
    "apps.payments.providers.IntaSendProvider", "apps.payments.providers.MpesaDarajaProvider", "apps.payments.providers.StripeProvider"])
INTASEND_SECRET_KEY = env("INTASEND_SECRET_KEY", default="")
# Requires an IntaSend wallet enabled for MPESA-B2C disbursements.
INTASEND_AUTO_PAYOUTS = env.bool("INTASEND_AUTO_PAYOUTS", default=False)
MPESA_ENV = env("MPESA_ENV", default="sandbox")  # sandbox | production
MPESA_CONSUMER_KEY = env("MPESA_CONSUMER_KEY", default="")
MPESA_CONSUMER_SECRET = env("MPESA_CONSUMER_SECRET", default="")
MPESA_SHORTCODE = env("MPESA_SHORTCODE", default="")
MPESA_PASSKEY = env("MPESA_PASSKEY", default="")
MPESA_TRANSACTION_TYPE = env("MPESA_TRANSACTION_TYPE", default="CustomerPayBillOnline")  # or CustomerBuyGoodsOnline
MPESA_CALLBACK_SECRET = env("MPESA_CALLBACK_SECRET", default="")  # random string embedded in the callback URL path
MPESA_VERIFY_CALLBACKS = env.bool("MPESA_VERIFY_CALLBACKS", default=True)  # confirm with STK query before crediting
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")
PAYMENT_HTTP_TIMEOUT = env.int("PAYMENT_HTTP_TIMEOUT", default=20)

# --- AI (Groq). Entirely optional: with no key every AI feature reports "not configured" and the UI hides it. ---
GROQ_API_KEY = env("GROQ_API_KEY", default="")
GROQ_BASE_URL = env("GROQ_BASE_URL", default="https://api.groq.com/openai/v1")
# Model names change over time: confirm current ones in the Groq console and set them here.
GROQ_MODEL = env("GROQ_MODEL", default="llama-3.3-70b-versatile")
GROQ_VISION_MODEL = env("GROQ_VISION_MODEL", default="meta-llama/llama-4-scout-17b-16e-instruct")
AI_CLIENT_CLASS = env("AI_CLIENT_CLASS", default="apps.ai.client.GroqClient")
AI_TIMEOUT = env.int("AI_TIMEOUT", default=25)
# Sending a customer's receipt/ID photo to a third-party AI service needs a lawful basis and a privacy-policy mention.
# Off by default; turn on only after you've handled that.
AI_ALLOW_EVIDENCE_PROCESSING = env.bool("AI_ALLOW_EVIDENCE_PROCESSING", default=False)
# Languages the server may machine-translate on first request (cached; flagged "machine translated").
AI_ALLOW_RUNTIME_TRANSLATION = env.bool("AI_ALLOW_RUNTIME_TRANSLATION", default=True)
