from pathlib import Path
from decouple import config as _env

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = _env(
    "SECRET_KEY",
    default="django-insecure-56_zyn2^rn)vtyq9b*hjn=p0n(u!1m(2v4jx=--o%ih_d*yh!f",
)
DEBUG = _env("DEBUG", default=True, cast=bool)
ALLOWED_HOSTS = _env(
    "ALLOWED_HOSTS",
    default="127.0.0.1,localhost",
    cast=lambda v: [s.strip() for s in v.split(",") if s.strip()],
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "coreApp",
    "gatwayApp",
    "erpSchools",
    "erpSchoolMobile",
    "organizationApp",
    "superAdmin",
    "erpSchoolsApi",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "newsmsm.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "newsmsm.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _env("DB_ORG_NAME", default="geniusmewar_organization"),
        "USER": _env("DB_ORG_USER", default=_env("DB_USER", default="postgres")),
        "PASSWORD": _env("DB_ORG_PASSWORD", default=_env("DB_PASSWORD", default="")),
        "HOST": _env("DB_ORG_HOST", default=_env("DB_HOST", default="localhost")),
        "PORT": _env("DB_ORG_PORT", default=_env("DB_PORT", default="5432")),
    },
    "institution": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _env("DB_INSTITUTION_NAME", default="geniusmewar_institution"),
        "USER": _env("DB_INSTITUTION_USER", default=_env("DB_USER", default="postgres")),
        "PASSWORD": _env("DB_INSTITUTION_PASSWORD", default=_env("DB_PASSWORD", default="")),
        "HOST": _env("DB_INSTITUTION_HOST", default=_env("DB_HOST", default="localhost")),
        "PORT": _env("DB_INSTITUTION_PORT", default=_env("DB_PORT", default="5432")),
    },
}

DATABASE_ROUTERS = [
    "newsmsm.routers.InstitutionRouter",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Razorpay Configuration
RAZORPAY_KEY_ID = _env("RAZORPAY_KEY_ID", default="")
RAZORPAY_KEY_SECRET = _env("RAZORPAY_KEY_SECRET", default="")

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "st"]

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "mdia"

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
LOGIN_URL = "/erpSchoolMobile/login/"
# ya agar URL name configured hai:
# LOGIN_URL = "erpSchoolMobile:login"

