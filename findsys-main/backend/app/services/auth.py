"""Opaque session authentication and common request guards."""

from datetime import datetime, timedelta, timezone
from functools import wraps
import hashlib
import secrets

from flask import current_app, g, jsonify, request
from sqlalchemy import select

from ..extensions import db
from ..models.auth import AuthSession

COOKIE_NAME = "sih_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_session(user) -> tuple[AuthSession, str]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    auth_session = AuthSession(
        user=user,
        token_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        expires_at=datetime.now(timezone.utc) + timedelta(days=current_app.config["AUTH_SESSION_DAYS"]),
    )
    db.session.add(auth_session)
    db.session.flush()
    return auth_session, raw_token


def set_session_cookie(response, raw_token: str):
    response.set_cookie(
        COOKIE_NAME,
        raw_token,
        max_age=current_app.config["AUTH_SESSION_DAYS"] * 24 * 60 * 60,
        httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
        path="/",
    )
    return response


def clear_session_cookie(response):
    response.delete_cookie(
        COOKIE_NAME, path="/", httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
    )
    return response


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        raw_token = request.cookies.get(COOKIE_NAME)
        if not raw_token:
            return jsonify(error="Authentication required."), 401

        auth_session = db.session.scalar(
            select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token))
        )
        if not auth_session:
            return jsonify(error="Session is invalid or expired. Please log in again."), 401

        expires_at = auth_session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            db.session.delete(auth_session)
            db.session.commit()
            return jsonify(error="Session is invalid or expired. Please log in again."), 401

        g.current_auth_session = auth_session
        g.current_user = auth_session.user
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not g.current_user.is_admin:
            return jsonify(error="Administrator access is required."), 403
        return view(*args, **kwargs)

    return wrapped


def csrf_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        supplied = request.headers.get("X-CSRF-Token", "")
        if not supplied or not secrets.compare_digest(supplied, g.current_auth_session.csrf_token):
            return jsonify(error="Security token is missing or invalid. Refresh and try again."), 403
        return view(*args, **kwargs)

    return wrapped
