"""IMI platform settings. Item 1: health check only. Everything private comes from ~/imi-dev/.env (see envconfig)."""
import os
from pathlib import Path

from .envconfig import load_from_process, security_settings

_values = load_from_process()
_security = security_settings(_values)

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = _values["SECRET_KEY"][:]  # slicing gives a plain string (the stars-printing wrapper is only for logs)
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"] + ([_security["PUBLIC_HOST"]] if _security.get("PUBLIC_HOST") else [])

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "rest_framework",
    "core",
    "people",
    "formdefs",
    "ledger",
    "alerts",
    "reports",          # reporting (28 Nov 2026): daily totals derived from the ledger, the report API and its PDF / Excel / Word files
    # Louis's office website design (30 Nov 2026, Ethan: "make the website exactly as his design ... with everything working"):
    "register", "designations", "visits", "evaluations", "has", "classification", "officecontent", "officeviews",
]
MIDDLEWARE = [
    "people.dbkind.DatabaseKindStartupCheck",       # real sign-in S5: refuses to start when IMI_ENV / IMI_DB_KIND and the database's mark disagree
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "people.auth.IdleTimeoutMiddleware",
]
ROOT_URLCONF = "imi.urls"
WSGI_APPLICATION = "imi.wsgi.application"
TEMPLATES = []

DATABASES = {"default": {**_values["db"], "PASSWORD": _values["db"]["PASSWORD"][:]}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TEST_RUNNER = "imi.testrunner.Runner"           # real sign-in S5: the test database is marked 'invented' (made-up data only)

# Deny by default: every API view needs a signed-in person unless it says otherwise in its own code.
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["core.access.RouteRequires"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["people.auth.BearerTokenAuthentication", "people.auth.ActivePersonSessionAuthentication"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}

LANGUAGE_CODE = "en-za"
TIME_ZONE = "Africa/Johannesburg"
USE_TZ = True

# Passwords (real sign-in S1, design 2.3 and 2.4): Django's PBKDF2-SHA256, named here so an upgrade cannot change it unnoticed.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
# The rules apply when a person CHOOSES a password (people.setupcodes). 10 characters for inspectors and vets, 12 for managers and above
# (people.passwords); no forced capitals or symbols and no forced changes.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "people.passwords.RoleMinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator", "OPTIONS": {"user_attributes": ("username",)}},
    {"NAME": "people.passwords.NotTheLoginOrNameValidator"},
]

# Sessions (manager page): 8 hours at most, 30 minutes idle (people.auth), HttpOnly and SameSite=Strict.
SESSION_COOKIE_AGE = 8 * 3600
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SAMESITE = "Strict"
# Secure cookies and https only outside development (real sign-in S1, design 2.13; envconfig.security_settings): on plain http on
# this Mac (development, the rehearsal) these are off; with IMI_ENV=pilot or production they are on, and the program refuses to start
# without an https IMI_PUBLIC_ORIGIN.
SESSION_COOKIE_SECURE = _security["SESSION_COOKIE_SECURE"]
CSRF_COOKIE_SECURE = _security["CSRF_COOKIE_SECURE"]
SECURE_SSL_REDIRECT = _security["SECURE_SSL_REDIRECT"]
SECURE_REDIRECT_EXEMPT = _security["SECURE_REDIRECT_EXEMPT"]
SECURE_HSTS_SECONDS = _security["SECURE_HSTS_SECONDS"]
SECURE_PROXY_SSL_HEADER = _security["SECURE_PROXY_SSL_HEADER"]
# The manager page reaches Django through the Next.js front end on this Mac (3480; the browser tests use 3481; the practice copy 3500).
# On a real server: exactly the one public https address.
CSRF_TRUSTED_ORIGINS = _security.get("CSRF_TRUSTED_ORIGINS") or ["http://127.0.0.1:3480", "http://127.0.0.1:3481",
                                                                  "http://localhost:3480", "http://127.0.0.1:3500",
                                                                  # the office rebuild's local builders (this PC only)
                                                                  "http://127.0.0.1:3601", "http://127.0.0.1:3602", "http://127.0.0.1:3603",
                                                                  "http://127.0.0.1:3604", "http://127.0.0.1:3605", "http://127.0.0.1:3606"]
if _security.get("DEMO_ORIGIN"):
    CSRF_TRUSTED_ORIGINS = CSRF_TRUSTED_ORIGINS + [_security["DEMO_ORIGIN"]]

# Which sign-in door may open (people.signin): development (invented data), pilot or production (real data). Empty: none.
IMI_ENV = _values.get("IMI_ENV", "")
IMI_DB_KIND = _values.get("IMI_DB_KIND", "")
IMI_REHEARSAL = _values.get("IMI_REHEARSAL", False)
IMI_PUBLIC_ORIGIN = _values.get("IMI_PUBLIC_ORIGIN", "")

# Mail: development NEVER reaches the network. Messages are written as files into ~/imi-dev/mail-catcher (outside the
# repository and OneDrive); tests use Django's in-memory outbox. The mail helper refuses any other backend (alerts.mailer).
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = str(Path.home() / "imi-dev" / "mail-catcher")
# The practice copy (scripts/practice-*.sh) keeps its caught mails apart: IMI_MAIL_DIR, and only a folder inside ~/imi-dev.
_mail_dir = os.environ.get("IMI_MAIL_DIR", "")
if _mail_dir:
    _p = Path(_mail_dir).resolve()
    if (Path.home() / "imi-dev").resolve() not in _p.parents:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured("IMI_MAIL_DIR must be a folder inside ~/imi-dev (development mail stays on this Mac)")
    EMAIL_FILE_PATH = str(_p)
DEFAULT_FROM_EMAIL = "imi-dev@imi-dev.invalid"

# The password and key are held as plain strings only inside this process.
IMI_HTTP_HOST = _values["http"]["host"]
IMI_HTTP_PORT = _values["http"]["port"]

# Logging (27 Nov 2026, test site log check): without this, Django dropped every INFO line, so sign-ins ("signed in: ...",
# "sign-in refused for ...") and the traceback of any server error were written nowhere. Now they go to the service's output
# (journalctl -u imi-backend), with the time in South African time AND its offset, so it cannot be mixed up with nginx's UTC times.
# Login names are masked by the code that logs them (mask_login); no password or token is ever logged. The lines also go on to the
# root logger (propagate), which has no handler of its own (so nothing is printed twice) but is where the tests listen (assertLogs).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s", "datefmt": "%Y-%m-%d %H:%M:%S%z"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "loggers": {
        "imi": {"handlers": ["console"], "level": "INFO", "propagate": True},
        "alerts": {"handlers": ["console"], "level": "INFO", "propagate": True},
        "ledger": {"handlers": ["console"], "level": "INFO", "propagate": True},
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# 28 Nov 2026 (test site): one manager page failed when opening a database connection took over 2 s on the busy shared server.
# Keep each worker thread's connection open for 60 s (checked before reuse) instead of opening a new one per request, and allow 10 s to connect.
# 60 s on the servers; a developer PC running many testers at once sets IMI_CONN_MAX_AGE=0 (runserver opens one connection per thread)
DATABASES["default"]["CONN_MAX_AGE"] = int(os.environ.get("IMI_CONN_MAX_AGE", "60"))
# Several builders test at once on one PC: each may name its own test database (IMI_TEST_DB_NAME), never the real one.
if os.environ.get("IMI_TEST_DB_NAME", "").startswith("test_"):
    DATABASES["default"]["TEST"] = {"NAME": os.environ["IMI_TEST_DB_NAME"]}
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DATABASES["default"].setdefault("OPTIONS", {})["connect_timeout"] = 10
