"""Flask route blueprints package and shared request helpers."""

from datetime import date, timedelta
from flask import request


def get_request_payload():
    """Return parsed JSON dictionary or form data from the current request."""
    if request.is_json:
        data = request.get_json(silent=False)
        return data if isinstance(data, dict) else {}
    return request.form


def default_date_window():
    """Return ISO-formatted (today, tomorrow) strings for booking date inputs."""
    today = date.today()
    return today.isoformat(), (today + timedelta(days=1)).isoformat()
