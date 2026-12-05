"""Which country a person's audience is in, and what that changes for trending ideas.

The country is a plain ISO code the person picks (Settings or the Input page). Before they pick, the browser's time zone gives a first
guess (Asia/Karachi -> PK); nothing is looked up from the person's network address and nothing is sent to a third party for this.
"""
# code -> (name, YouTube interface language for search suggestions)
COUNTRIES: dict[str, tuple[str, str]] = {
    "PK": ("Pakistan", "en"),
    "US": ("United States", "en"),
    "GB": ("United Kingdom", "en"),
    "IN": ("India", "en"),
    "AE": ("United Arab Emirates", "en"),
    "SA": ("Saudi Arabia", "ar"),
    "CA": ("Canada", "en"),
    "AU": ("Australia", "en"),
    "BD": ("Bangladesh", "en"),
    "TR": ("Türkiye", "tr"),
    "ID": ("Indonesia", "id"),
    "NG": ("Nigeria", "en"),
    "EG": ("Egypt", "ar"),
    "DE": ("Germany", "de"),
    "FR": ("France", "fr"),
    "BR": ("Brazil", "pt"),
    "MX": ("Mexico", "es"),
}
DEFAULT = "PK"

_TIMEZONES = {
    "Asia/Karachi": "PK", "Asia/Kolkata": "IN", "Asia/Calcutta": "IN", "Asia/Dubai": "AE", "Asia/Riyadh": "SA", "Asia/Dhaka": "BD",
    "Europe/London": "GB", "America/Toronto": "CA", "America/Vancouver": "CA", "Australia/Sydney": "AU", "Australia/Melbourne": "AU",
    "Europe/Istanbul": "TR", "Asia/Jakarta": "ID", "Africa/Lagos": "NG", "Africa/Cairo": "EG", "Europe/Berlin": "DE",
    "Europe/Paris": "FR", "America/Sao_Paulo": "BR", "America/Mexico_City": "MX",
    "America/New_York": "US", "America/Chicago": "US", "America/Denver": "US", "America/Los_Angeles": "US",
}


def clean(code: str | None) -> str | None:
    """A supported upper-case ISO code, or None when empty/unknown (so a typo is never stored)."""
    c = (code or "").strip().upper()
    return c if c in COUNTRIES else None


def from_timezone(tz: str | None) -> str:
    return _TIMEZONES.get((tz or "").strip(), DEFAULT)


def resolve(requested: str | None, saved: str | None) -> str:
    """What the request asked for, else what the person saved, else the default."""
    return clean(requested) or clean(saved) or DEFAULT


def name(code: str) -> str:
    return COUNTRIES.get(code, (code, "en"))[0]


def language(code: str) -> str:
    return COUNTRIES.get(code, (code, "en"))[1]


def listing() -> list[dict]:
    return [{"code": c, "name": v[0]} for c, v in COUNTRIES.items()]
