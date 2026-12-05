import json
import logging

from app.logging_config import JsonFormatter


def test_json_formatter_includes_request_id_when_present() -> None:
    record = logging.LogRecord(
        name="app.main",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Unhandled request error",
        args=(),
        exc_info=None,
    )
    record.request_id = "request-123"

    payload = json.loads(JsonFormatter().format(record))

    assert payload["request_id"] == "request-123"
    assert payload["message"] == "Unhandled request error"


def test_json_formatter_includes_exception_traceback() -> None:
    try:
        raise RuntimeError("unexpected failure")
    except RuntimeError:
        record = logging.LogRecord(
            name="app.main",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Unhandled request error",
            args=(),
            exc_info=__import__("sys").exc_info(),
        )

    payload = json.loads(JsonFormatter().format(record))

    assert "RuntimeError: unexpected failure" in payload["exception"]
    assert "Traceback" in payload["exception"]
