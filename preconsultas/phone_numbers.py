"""Canonical phone identity shared by Aurora and the WhatsApp channel."""
import re

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat


class PhoneNumberError(ValueError):
    pass


def normalize_phone(value, *, default_region="BR"):
    """Return E.164 digits only; national input is interpreted in Brazil by default.

    Unprefixed international-looking values are deliberately not guessed. A caller
    must provide ``+``/``00`` or an explicit country-code selector.
    """
    if not isinstance(value, str):
        raise PhoneNumberError("invalid_phone")
    raw = value.strip()
    if not raw or not re.fullmatch(r"\+?[0-9() .-]+", raw):
        raise PhoneNumberError("invalid_phone")
    compact = re.sub(r"[() .-]", "", raw)
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    elif compact.startswith("+"):
        pass
    elif default_region == "BR":
        digits = compact
        if digits.startswith("55") and len(digits) in {12, 13}:
            compact = "+" + digits
    try:
        parsed = phonenumbers.parse(compact, default_region if not compact.startswith("+") else None)
    except NumberParseException:
        raise PhoneNumberError("invalid_phone") from None
    if not phonenumbers.is_valid_number(parsed):
        raise PhoneNumberError("invalid_phone")
    if parsed.country_code == 55:
        # Aurora captures a WhatsApp mobile contact: Brazilian numbers need
        # DDD plus the nine-digit mobile subscriber number.
        national = str(parsed.national_number)
        if len(national) != 11 or national[2] != "9":
            raise PhoneNumberError("invalid_phone")
    if parsed.country_code == 55 and phonenumbers.region_code_for_number(parsed) != "BR":
        raise PhoneNumberError("invalid_phone")
    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164).lstrip("+")


def format_phone(value, *, default_region="BR"):
    """Format a canonical or legacy phone for people, without changing storage."""
    canonical = normalize_phone(value, default_region=default_region)
    parsed = phonenumbers.parse("+" + canonical, None)
    if parsed.country_code == 55:
        national = str(parsed.national_number)
        area, subscriber = national[:2], national[2:]
        if len(subscriber) == 9:
            subscriber = f"{subscriber[:5]}-{subscriber[5:]}"
        elif len(subscriber) == 8:
            subscriber = f"{subscriber[:4]}-{subscriber[4:]}"
        return f"+55 ({area}) {subscriber}"
    return phonenumbers.format_number(parsed, PhoneNumberFormat.INTERNATIONAL)


def phone_identity(value):
    """Best-effort canonical identity for comparisons against legacy rows."""
    try:
        return normalize_phone(value)
    except PhoneNumberError:
        return None
