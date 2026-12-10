"""Input validation helpers for forms and JSON APIs."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,19}$")
REG_NO_RE = re.compile(r"^[A-Za-z0-9\- ]{4,30}$")

VEHICLE_TYPES = {"car", "bike"}
FUEL_TYPES = {"petrol", "diesel", "electric", "hybrid"}
TRANSMISSIONS = {"manual", "automatic"}
VEHICLE_STATUSES = {"available", "maintenance", "inactive"}
PAYMENT_METHODS = {"card", "upi", "net_banking", "cash"}
PAYMENT_STATUSES = {"pending", "paid", "refunded", "failed"}
FUEL_LEVELS = {"empty", "quarter", "half", "three_quarters", "full"}
VEHICLE_CONDITIONS = {"excellent", "good", "minor_damage", "major_damage"}
BOOKING_STATUSES = {"pending", "confirmed", "active", "completed", "cancelled", "rejected"}


class ValidationError(ValueError):
    """Raised when user-supplied input fails validation."""


def require_non_empty(value, field_label, max_len=255, min_len=1):
    """Strip string input, enforce non-empty, min_len, and maximum length."""
    if value is None:
        raise ValidationError(f"{field_label} is required.")
    cleaned = str(value).strip()
    if not cleaned:
        raise ValidationError(f"{field_label} cannot be empty.")
    if len(cleaned) < min_len:
        raise ValidationError(f"{field_label} must be at least {min_len} characters.")
    if len(cleaned) > max_len:
        raise ValidationError(f"{field_label} must be at most {max_len} characters.")
    return cleaned


def validate_email(email):
    """Normalize and validate an email address."""
    cleaned = require_non_empty(email, "Email", 150).lower()
    if not EMAIL_RE.match(cleaned):
        raise ValidationError("Please enter a valid email address.")
    return cleaned


def validate_phone(phone):
    """Validate phone number format."""
    cleaned = require_non_empty(phone, "Phone number", 20)
    if not PHONE_RE.match(cleaned):
        raise ValidationError("Please enter a valid phone number (7-20 digits).")
    return cleaned


def validate_password(password):
    """Enforce minimum password strength."""
    if not password or len(str(password)) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if len(str(password)) > 128:
        raise ValidationError("Password is too long.")
    return str(password)


def validate_enum(value, allowed, field_label):
    """Validate a value belongs to an allowed set."""
    if value is None:
        raise ValidationError(f"{field_label} is required.")
    cleaned = str(value).strip().lower()
    if cleaned not in allowed:
        options = ", ".join(sorted(allowed))
        raise ValidationError(f"Invalid {field_label}. Must be one of: {options}.")
    return cleaned


def parse_date(value, field_label="Date"):
    """Parse an ISO YYYY-MM-DD date string into a date object."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raw = require_non_empty(value, field_label, 20)
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field_label} must be in YYYY-MM-DD format.") from exc


def parse_datetime(value, field_label="Date/Time"):
    """Parse an ISO datetime string (YYYY-MM-DDTHH:MM or YYYY-MM-DD HH:MM[:SS])."""
    if isinstance(value, datetime):
        return value
    raw = require_non_empty(value, field_label, 40).replace("T", " ").rstrip("Z")
    if "." in raw:
        raw = raw.split(".", 1)[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise ValidationError(f"{field_label} must be a valid date/time (YYYY-MM-DD HH:MM).")


def validate_rental_dates(start_str, end_str, allow_past=False, max_days=90):
    """Validate rental start and end dates and return (start_date, end_date, total_days)."""
    start_date = parse_date(start_str, "Start date")
    end_date = parse_date(end_str, "End date")

    if not allow_past and start_date < date.today():
        raise ValidationError("Start date cannot be in the past.")
    if end_date < start_date:
        raise ValidationError("End date must be on or after the start date.")

    total_days = (end_date - start_date).days + 1
    if total_days > max_days:
        raise ValidationError(f"Rental duration cannot exceed {max_days} days.")
    return start_date, end_date, total_days


def parse_decimal(value, field_label, min_val=Decimal("0.00"), max_val=Decimal("1000000.00"), strict_positive=False):
    """Parse and range-check a decimal monetary value."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{field_label} is required.")
    try:
        dec = Decimal(str(value).strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"{field_label} must be a valid number.") from exc

    if strict_positive and dec <= Decimal("0.00"):
        raise ValidationError(f"{field_label} must be greater than 0.")
    if dec < min_val or dec > max_val:
        raise ValidationError(f"{field_label} must be between {min_val} and {max_val}.")
    return dec


def parse_int(value, field_label, min_val=0, max_val=9999999, required=True):
    """Parse and range-check an integer value (rejecting booleans)."""
    if isinstance(value, bool):
        raise ValidationError(f"{field_label} must be a whole number.")
    if value is None or str(value).strip() == "":
        if not required:
            return None
        raise ValidationError(f"{field_label} is required.")
    try:
        num = int(str(value).strip())
    except ValueError as exc:
        raise ValidationError(f"{field_label} must be a whole number.") from exc
    if num < min_val or num > max_val:
        raise ValidationError(f"{field_label} must be between {min_val} and {max_val}.")
    return num


def parse_bool(value, default=False):
    """Parse boolean values safely from native bools or form/JSON strings."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    cleaned = str(value).strip().lower()
    if cleaned in ("true", "1", "yes", "on"):
        return True
    if cleaned in ("false", "0", "no", "off", ""):
        return False
    raise ValidationError(f"Invalid boolean value: {value}")


def validate_vehicle_payload(data):
    """Validate and normalize vehicle create/update payload."""
    vehicle_type = validate_enum(data.get("vehicle_type"), VEHICLE_TYPES, "vehicle type")
    brand = require_non_empty(data.get("brand"), "Brand", 60)
    model = require_non_empty(data.get("model"), "Model", 80)
    year = parse_int(data.get("year"), "Year", min_val=1980, max_val=2100)
    reg_no = require_non_empty(data.get("registration_number"), "Registration number", 30).upper()
    if not REG_NO_RE.match(reg_no):
        raise ValidationError("Registration number must be 4-30 alphanumeric/hyphen characters.")

    category = require_non_empty(data.get("category"), "Category", 50)
    fuel_type = validate_enum(data.get("fuel_type"), FUEL_TYPES, "fuel type")
    transmission = validate_enum(data.get("transmission"), TRANSMISSIONS, "transmission")
    seating_capacity = parse_int(data.get("seating_capacity", 2 if vehicle_type == "bike" else 5), "Seating capacity", min_val=1, max_val=20)
    daily_rate = parse_decimal(data.get("daily_rate"), "Daily rate", strict_positive=True)
    security_deposit = parse_decimal(data.get("security_deposit", "0.00"), "Security deposit", min_val=Decimal("0.00"))
    status = validate_enum(data.get("status", "available"), VEHICLE_STATUSES, "status")

    default_img = f"/static/images/{'car-sedan.jpg' if vehicle_type == 'car' else 'bike-sport.jpg'}"
    image_url = (data.get("image_url") or "").strip() or default_img
    if len(image_url) > 255:
        raise ValidationError("Image URL must be at most 255 characters.")
    if image_url.startswith("//") or image_url.startswith("/\\") or any(ch.isspace() for ch in image_url):
        raise ValidationError("Image URL cannot contain spaces or protocol-relative paths.")
    if not (image_url.startswith("/") or image_url.startswith("http://") or image_url.startswith("https://")):
        raise ValidationError("Image URL must start with /, http://, or https://.")

    description = (data.get("description") or "").strip()[:2000]

    return {
        "vehicle_type": vehicle_type,
        "brand": brand,
        "model": model,
        "year": year,
        "registration_number": reg_no,
        "category": category,
        "fuel_type": fuel_type,
        "transmission": transmission,
        "seating_capacity": seating_capacity,
        "daily_rate": daily_rate,
        "security_deposit": security_deposit,
        "status": status,
        "image_url": image_url,
        "description": description,
    }
