import logging

from flask import Flask, redirect, url_for, session, request, jsonify
from flask_cors import CORS
from healthcheck import HealthCheck
from prometheus_client import generate_latest
from authlib.integrations.flask_client import OAuth
from werkzeug.exceptions import RequestEntityTooLarge

from utils.logging import set_logging_configuration
from utils.config import DEBUG, PORT, COOKIE_SECRET, KEYCLOAK_URL, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET, DISABLE_KEYCLOAK, DISABLE_KEYCLOAK_ROLES, DISABLE_KEYCLOAK_USER_EMAIL, DISABLE_KEYCLOAK_USER_NAME, MAX_UPLOAD_BYTES
from api_endpoints import api_endpoints
from utils.access_control import with_default_roles
from controllers.user_controller import warm_azure_ad_cache
from utils.db_connection import create_db_client, add_missing_columns

set_logging_configuration()
logger = logging.getLogger(__name__)


def _client_roles(claims):
    roles = ((claims.get('resource_access') or {}).get(KEYCLOAK_CLIENT_ID) or {}).get('roles')
    return [str(r) for r in roles] if isinstance(roles, list) else []


def _minimal_userinfo(*claim_sources):
    # The session is stored in a cookie; the full Keycloak userinfo can exceed the
    # ~4KB browser limit, causing the cookie to be silently dropped after login.
    # Client roles are merged from all sources (ID token and userinfo endpoint),
    # since Keycloak's mapper config decides which of them carries the roles.
    sources = [c for c in claim_sources if isinstance(c, dict)]
    if not sources:
        return {}

    roles = []
    for claims in sources:
        roles += [r for r in _client_roles(claims) if r not in roles]

    def first(key):
        return next((c[key] for c in sources if c.get(key)), None)

    return {
        'name': first('name'),
        'email': first('email'),
        'preferred_username': first('preferred_username'),
        'roles': roles,
    }


def create_app():
    app = Flask(__name__, static_folder='dist')
    CORS(app, allow_headers=['Content-Type', 'usermail', 'X-External-Access-Key'])

    # Reject oversized request bodies early (before buffering/parsing form-data).
    # This primarily protects file upload endpoints.
    app.config['MAX_CONTENT_LENGTH'] = MAX_UPLOAD_BYTES

    @app.errorhandler(RequestEntityTooLarge)
    def handle_request_entity_too_large(_err):
        return jsonify({"error": "File too large"}), 413

    # Flask sessions are used for Keycloak auth and (in dev) for DISABLE_KEYCLOAK.
    app.secret_key = COOKIE_SECRET

    @app.after_request
    def add_security_headers(response):
        # Defense-in-depth: avoid sending URLs as referrers to other origins.
        # (Fragments aren't included in Referer, but this also covers other URLs.)
        response.headers.setdefault('Referrer-Policy', 'no-referrer')
        return response

    if DISABLE_KEYCLOAK:
        @app.before_request
        def seed_fake_user_session():
            # Dev-only: simulate Keycloak userinfo in a server-side session so
            # authorization uses a stable identity (not spoofable headers).
            raw_roles = (DISABLE_KEYCLOAK_ROLES or '').strip()
            roles = [r.strip() for r in raw_roles.split(',') if r.strip()]
            configured_name = (DISABLE_KEYCLOAK_USER_NAME or '').strip()
            configured_email = (DISABLE_KEYCLOAK_USER_EMAIL or '').strip()

            if 'user' in session:
                # Keep a stable identity, but enforce roles from config so a
                # stale session cookie doesn't accidentally retain old identity
                # or drop privileges.
                user = session.get('user') or {}
                if configured_name:
                    user['name'] = configured_name
                else:
                    user.setdefault('name', 'Test Testsen')

                if configured_email:
                    user['email'] = configured_email
                else:
                    user.setdefault('email', '')

                user['roles'] = roles
                user.pop('resource_access', None)
                session['user'] = user
                return None

            email = configured_email

            session['user'] = {
                'name': configured_name or 'Test Testsen',
                'email': email,
                'roles': roles,
            }

        @app.route('/api/userinfo')
        def user_info():
            user = session.get('user', {})
            return {**user, 'roles': with_default_roles(user.get('roles'))}, 200
    else:
        oauth = OAuth(app)

        oauth.register(name='keycloak', client_id=KEYCLOAK_CLIENT_ID, client_secret=KEYCLOAK_CLIENT_SECRET, server_metadata_url=f'{KEYCLOAK_URL.rstrip("/")}/.well-known/openid-configuration', client_kwargs={'scope': 'openid profile email'})

        @app.before_request
        def check_authenticated():
            # Sessions created before roles were stored top-level must log in again.
            if 'user' in session and 'roles' not in (session.get('user') or {}):
                session.pop('user', None)

            if 'user' in session:
                return None

            # Always allow static assets for the SPA to load.
            if request.path.startswith('/assets/'):
                return None

            if request.path == '/favicon.ico':
                return None

            # Allow the external access flow only on the ForløbOverview route.
            if request.path == '/forloeb-overview' and request.args.get('external', '').lower() == 'true':
                return None

            # Allow external API endpoints (they validate via accessKey).
            if request.path.startswith('/api/external/'):
                return None

            # Allow userinfo lookup to return a JSON 401 (frontend falls back to Public).
            if request.path == '/api/userinfo':
                return None

            if request.path not in ['/login', '/auth', '/healthz', '/metrics', '/api/cron/notify-expired-tasks', '/api/cron/notify-upcoming-tasks', '/api/cron/send-planned-mails']:
                return redirect(url_for("login"))

        @app.route("/login")
        def login():
            redirect_uri = url_for("auth", _external=True)
            return oauth.keycloak.authorize_redirect(redirect_uri)

        @app.route("/auth")
        def auth():
            token = oauth.keycloak.authorize_access_token()
            try:
                endpoint_userinfo = oauth.keycloak.userinfo(token=token)
            except Exception:
                logger.warning('Could not fetch Keycloak userinfo endpoint; using ID token claims only', exc_info=True)
                endpoint_userinfo = None
            session["user"] = _minimal_userinfo(token.get('userinfo'), endpoint_userinfo)
            return redirect("/")

        @app.route('/api/userinfo')
        def user_info():
            if 'user' in session:
                user = session['user']
                return {**user, 'roles': with_default_roles(user.get('roles'))}, 200
            else:
                return jsonify({"error": "Not authenticated"}), 401

    # Create database client
    create_db_client()
    add_missing_columns()

    # Import + transform Azure data (only refresh if missing or older than 24h)
    warm_azure_ad_cache(max_age_hours=24)

    health = HealthCheck()

    app.add_url_rule('/healthz', 'healthcheck', view_func=lambda: health.run())
    app.add_url_rule('/metrics', 'metrics', view_func=generate_latest)

    app.register_blueprint(api_endpoints)

    @app.route('/assets/<path:path>')
    def static_file(path):
        return app.send_static_file('assets/' + path)

    @app.route('/', defaults={'path': ''})
    @app.route('/<path:path>')
    def index(path):
        return app.send_static_file('index.html')

    return app


app = create_app()


if __name__ == '__main__':  # pragma: no cover
    app.run(debug=DEBUG, host='0.0.0.0', port=PORT)
