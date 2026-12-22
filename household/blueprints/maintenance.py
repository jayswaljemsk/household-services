"""The nightly reset of the public demo, called by the host's scheduler."""

import hmac

from flask import Blueprint, abort, current_app, jsonify, request

from .. import seed

bp = Blueprint("maintenance", __name__)


@bp.get("/internal/reset-demo")
def reset_demo():
    """The scheduler can only send GET, so a secret in the header guards this instead."""
    secret = current_app.config["CRON_SECRET"]
    sent = request.headers.get("Authorization", "")
    if not (current_app.config["DEMO_MODE"] and secret):
        abort(404)
    if not hmac.compare_digest(sent.encode(), f"Bearer {secret}".encode()):
        abort(404)
    seed.reset_demo()
    return jsonify(status="reset")
