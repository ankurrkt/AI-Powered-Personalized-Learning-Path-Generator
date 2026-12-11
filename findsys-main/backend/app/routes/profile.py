"""Authenticated student profile endpoints."""

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..services.auth import csrf_required, login_required
from ..services.profile_validation import apply_profile, serialize_profile, validate_profile

profile_bp = Blueprint("profile", __name__)


@profile_bp.get("")
@login_required
def get_profile():
    return jsonify(profile=serialize_profile(g.current_user.profile))


@profile_bp.put("")
@login_required
@csrf_required
def update_profile():
    values, errors = validate_profile(request.get_json(silent=True))
    if errors:
        return jsonify(error="Please correct the highlighted profile fields.", fields=errors), 400

    try:
        apply_profile(g.current_user.profile, values)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Your profile could not be saved. Please try again."), 500

    return jsonify(profile=serialize_profile(g.current_user.profile))
