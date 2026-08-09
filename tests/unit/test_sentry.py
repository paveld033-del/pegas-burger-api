from app.core.sentry import _redact_event


def test_sentry_event_redaction_removes_graphql_input_and_credentials():
    event = {
        "user": {"id": "sensitive"},
        "request": {
            "data": {"password": "sensitive"},
            "cookies": {"session": "sensitive"},
            "headers": {
                "authorization": "Bearer sensitive",
                "cookie": "session=sensitive",
                "content-type": "application/json",
            },
        },
    }

    redacted = _redact_event(event, {})  # type: ignore[arg-type]

    assert redacted is not None
    assert "user" not in redacted
    request = redacted["request"]
    assert "data" not in request
    assert "cookies" not in request
    assert request["headers"] == {"content-type": "application/json"}
