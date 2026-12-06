"""Settings come from the environment (in practice ~/imi-dev/.env), never from the code.

The program talks only to this Mac: the database host and the web address must be loopback, and the
database port may never be 5432 (that is Meat Factor X's server).
"""
import os
import re
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
MFX_DB_PORT = 5432
# Real sign-in S1/S5 (design 19 Nov 2026, 2.11 point 6 and 2.13): the only values IMI_ENV may have. Empty = no sign-in door open
# (the management commands and the test suite run so).
IMI_ENVS = ("", "development", "pilot", "production")
REAL_ENVS = ("pilot", "production")
DB_KINDS = ("", "invented", "real")
REHEARSAL_DB = "imi_rehearsal"          # the one database the plain-http rehearsal switch is allowed on (this Mac only)


class _Secret(str):
    """A string that prints as stars, so a settings dump or a log line never shows the password."""
    def __repr__(self):
        return "'***'"

    def __str__(self):
        return "***"


class _SafeDict(dict):
    """A dictionary whose repr hides the secret values but whose lookups return the real ones."""
    def __repr__(self):
        return "{" + ", ".join(f"{k!r}: {'***' if k in ('PASSWORD', 'SECRET_KEY') else v!r}" for k, v in self.items()) + "}"

    __str__ = __repr__


def read_env_file(path):
    """KEY=value lines; blank lines and # comments ignored. No quoting rules, no expansion."""
    values = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value
    return values


def _need(env, key):
    v = env.get(key)
    if v is None or v == "":
        raise ImproperlyConfigured(f"missing setting {key}")
    return v


def _port(env, key):
    raw = _need(env, key)
    if not re.fullmatch(r"\d+", raw) or not (1 <= int(raw) <= 65535):
        raise ImproperlyConfigured(f"setting {key} must be a port number")
    return int(raw)


def load_settings_values(env):
    db_host = _need(env, "IMI_DB_HOST")
    if db_host not in LOOPBACK:
        raise ImproperlyConfigured("IMI_DB_HOST must be this machine (127.0.0.1)")
    db_port = _port(env, "IMI_DB_PORT")
    if db_port == MFX_DB_PORT:
        raise ImproperlyConfigured("IMI_DB_PORT must not be 5432: that is Meat Factor X's database")
    http_host = env.get("IMI_HTTP_HOST") or "127.0.0.1"
    if http_host not in LOOPBACK:
        raise ImproperlyConfigured("IMI_HTTP_HOST must be this machine (127.0.0.1)")
    secret = _need(env, "IMI_SECRET_KEY")
    if len(secret) < 50:
        raise ImproperlyConfigured("IMI_SECRET_KEY must be at least 50 characters")
    imi_env = env.get("IMI_ENV", "")
    if imi_env not in IMI_ENVS:
        raise ImproperlyConfigured("IMI_ENV must be empty, development, pilot or production")
    db_kind = env.get("IMI_DB_KIND", "")
    if db_kind not in DB_KINDS:
        raise ImproperlyConfigured("IMI_DB_KIND must be empty, invented or real")
    if (imi_env == "development" and db_kind == "real") or (imi_env in REAL_ENVS and db_kind == "invented"):
        raise ImproperlyConfigured(f"IMI_ENV={imi_env} does not go with IMI_DB_KIND={db_kind}: development runs on invented data only, "
                                   "the pilot and production on real data only")
    rehearsal = env.get("IMI_REHEARSAL", "")
    if rehearsal not in ("", "1"):
        raise ImproperlyConfigured("IMI_REHEARSAL must be empty or 1")
    if rehearsal == "1" and (env.get("IMI_DB_NAME") != REHEARSAL_DB or imi_env not in REAL_ENVS):
        raise ImproperlyConfigured(f"IMI_REHEARSAL=1 is allowed only with IMI_ENV=pilot or production on the database {REHEARSAL_DB} "
                                   "(the rehearsal on this Mac, plain http on 127.0.0.1)")
    origin = env.get("IMI_PUBLIC_ORIGIN", "")
    if imi_env in REAL_ENVS and rehearsal != "1":
        u = urlsplit(origin)
        if u.scheme != "https" or not u.hostname or u.path not in ("", "/") or u.query or u.fragment:
            raise ImproperlyConfigured("IMI_ENV=pilot or production needs IMI_PUBLIC_ORIGIN, the one https address people use "
                                       "(for example https://imi.example.co.za): no real sign-in on plain http")
        origin = f"https://{u.netloc}"
    elif origin:
        raise ImproperlyConfigured("IMI_PUBLIC_ORIGIN is only for IMI_ENV=pilot or production (not in the rehearsal)")
    demo_origin = env.get("IMI_DEMO_ORIGIN", "")
    if demo_origin:
        # The test site for the phone app (demo, invented data only): ONE extra https address the office page may post from. Never in
        # the pilot or production (they have exactly IMI_PUBLIC_ORIGIN) and never on a database that is not marked invented.
        if imi_env != "development" or db_kind != "invented":
            raise ImproperlyConfigured("IMI_DEMO_ORIGIN is only for IMI_ENV=development on an invented-data database")
        du = urlsplit(demo_origin)
        if (du.scheme != "https" or not du.hostname or du.path not in ("", "/") or du.query or du.fragment or du.username
                or du.password or "*" in demo_origin or du.hostname in LOOPBACK):
            raise ImproperlyConfigured("IMI_DEMO_ORIGIN must be one https address with a host name only (for example https://imi-test.example.co.za)")
        demo_origin = f"https://{du.netloc}"
    return _SafeDict(
        db=_SafeDict(
            ENGINE="django.db.backends.postgresql", HOST=db_host, PORT=db_port,
            NAME=_need(env, "IMI_DB_NAME"), USER=_need(env, "IMI_DB_USER"),
            PASSWORD=_Secret(_need(env, "IMI_DB_PASSWORD")),
            OPTIONS={"connect_timeout": 2},
        ),
        http=_SafeDict(host=http_host, port=_port(env, "IMI_HTTP_PORT")),
        SECRET_KEY=_Secret(secret),
        IMI_ENV=imi_env,
        IMI_DB_KIND=db_kind,
        IMI_REHEARSAL=rehearsal == "1",
        IMI_PUBLIC_ORIGIN=origin,
        IMI_DEMO_ORIGIN=demo_origin,
    )


def security_settings(values):
    """Cookies and https (design 2.13). Development and the rehearsal: plain http on this Mac. The pilot and production: secure cookies,
    https only (http is sent to https), HSTS (1 day to start), and exactly the one public address."""
    on_https = values["IMI_ENV"] in REAL_ENVS and not values["IMI_REHEARSAL"]
    out = {"SESSION_COOKIE_SECURE": on_https, "CSRF_COOKIE_SECURE": on_https, "SECURE_SSL_REDIRECT": on_https,
           "SECURE_HSTS_SECONDS": 86400 if on_https else 0, "SECURE_PROXY_SSL_HEADER": None, "SECURE_REDIRECT_EXEMPT": []}
    if on_https:
        origin = values["IMI_PUBLIC_ORIGIN"]
        out.update(SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),     # the front proxy on the same server says https
                   SECURE_REDIRECT_EXEMPT=[r"^api/healthz$", r"^api/readyz$"],          # the server's own monitor asks over loopback
                   PUBLIC_HOST=urlsplit(origin).hostname, CSRF_TRUSTED_ORIGINS=[origin])
    elif values.get("IMI_DEMO_ORIGIN"):
        out["DEMO_ORIGIN"] = values["IMI_DEMO_ORIGIN"]      # the phone-app test site (invented data): one more trusted https origin
    return out


def load_from_process():
    """Real environment variables win; the private file fills what is missing."""
    env = dict(os.environ)
    path = os.environ.get("IMI_ENV_FILE") or os.path.expanduser("~/imi-dev/.env")
    if os.path.exists(path):
        for k, v in read_env_file(path).items():
            env.setdefault(k, v)
    return load_settings_values(env)
