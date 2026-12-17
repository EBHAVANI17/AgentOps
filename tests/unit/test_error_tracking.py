"""Sentry error tracking: off by default, and events are scrubbed before sending."""

from app.observability import error_tracking
from app.observability.error_tracking import init_error_tracking, scrub_event


def test_off_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(error_tracking, "_initialized", False)
    assert init_error_tracking() is False


def test_scrub_event_removes_bodies_cookies_and_secrets():
    event = {
        "message": "tool failed: api_key=sk_live_1234567890abcdef",
        "request": {
            "data": {"payload": "customer record"},
            "cookies": {"agentops_session": "abc"},
            "headers": {
                "Authorization": "Bearer abc.def.ghi",
                "X-Api-Key": "plainkey",
                "User-Agent": "pytest",
            },
        },
        "exception": {"values": [{"value": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.x.y"}]},
    }
    out = scrub_event(event)
    blob = repr(out)
    assert "sk_live_1234567890abcdef" not in blob
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in blob
    assert "plainkey" not in blob
    assert "customer record" not in blob
    assert "agentops_session" not in blob
    assert out["request"]["headers"]["User-Agent"] == "pytest"


def test_bad_sample_rate_falls_back_to_zero(monkeypatch):
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "lots")
    assert error_tracking._sample_rate() == 0.0
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "5")
    assert error_tracking._sample_rate() == 1.0
