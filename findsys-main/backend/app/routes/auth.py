"""Registration, login, logout, and session introspection endpoints."""

import re
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models.auth import AuthSession, User
from ..models.student_profile import StudentProfile
from ..services.auth import (
    COOKIE_NAME,
    clear_session_cookie,
    csrf_required,
    hash_token,
    issue_session,
    login_required,
    set_session_cookie,
)

auth_bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _user_json(user):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.profile.display_name if user.profile else "",
        "is_admin": user.is_admin,
    }


@auth_bp.post("/register")
def register():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send registration details as JSON."), 400

    full_name, email, password = payload.get("full_name"), payload.get("email"), payload.get("password")
    if not isinstance(full_name, str) or not 1 <= len(full_name.strip()) <= 120:
        return jsonify(error="Full name must be between 1 and 120 characters.", field="full_name"), 400
    if not isinstance(email, str) or len(email.strip()) > 254 or not EMAIL_RE.match(email.strip()):
        return jsonify(error="Enter a valid email address.", field="email"), 400
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        return jsonify(error="Password must be between 10 and 128 characters.", field="password"), 400

    normalized_email = email.strip().casefold()
    user = User(email=normalized_email, password_hash=generate_password_hash(password, method="scrypt"))
    user.profile = StudentProfile(display_name=full_name.strip())
    db.session.add(user)
    try:
        db.session.flush()
        auth_session, raw_token = issue_session(user)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="An account with this email already exists.", field="email"), 409

    response = jsonify(user=_user_json(user), csrf_token=auth_session.csrf_token)
    response.status_code = 201
    return set_session_cookie(response, raw_token)


@auth_bp.post("/login")
def login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("email"), str) or not isinstance(payload.get("password"), str):
        return jsonify(error="Email and password are required."), 400
    if len(payload["password"]) > 128:
        return jsonify(error="Email or password is incorrect."), 401

    email = payload["email"].strip().casefold()
    user = db.session.scalar(select(User).where(User.email == email))
    if not user or not check_password_hash(user.password_hash, payload["password"]):
        return jsonify(error="Email or password is incorrect."), 401

    now = datetime.now(timezone.utc)
    for auth_session in list(user.auth_sessions):
        expires_at = auth_session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            db.session.delete(auth_session)
    auth_session, raw_token = issue_session(user)
    db.session.commit()
    response = jsonify(user=_user_json(user), csrf_token=auth_session.csrf_token)
    return set_session_cookie(response, raw_token)


@auth_bp.post("/logout")
@login_required
@csrf_required
def logout():
    db.session.delete(g.current_auth_session)
    db.session.commit()
    return clear_session_cookie(jsonify(message="You have been logged out."))


@auth_bp.get("/session")
def session_status():
    raw_token = request.cookies.get(COOKIE_NAME)
    if not raw_token:
        return jsonify(authenticated=False), 200

    auth_session = db.session.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token)))
    if not auth_session:
        return jsonify(authenticated=False), 200

    expires_at = auth_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        db.session.delete(auth_session)
        db.session.commit()
        return clear_session_cookie(jsonify(authenticated=False))

    return jsonify(authenticated=True, user=_user_json(auth_session.user), csrf_token=auth_session.csrf_token)
