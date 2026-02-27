"""
Tests for structlog structured logging configuration.
TDD Phase 1: RED - Tests for Task 1.5.
Verifies src/frameworks/logging/structured_logger.py with JSON output,
timestamp, level, and context information.
"""
import json
import logging
from io import StringIO

import pytest
import structlog


class TestStructuredLoggerModuleExists:
    """Test that the structured logger module exists and is importable."""

    def test_module_exists(self):
        """src/frameworks/logging/structured_logger.py must exist."""
        from pathlib import Path

        path = Path(__file__).parent.parent / "src" / "frameworks" / "logging" / "structured_logger.py"
        assert path.is_file(), "src/frameworks/logging/structured_logger.py must exist"

    def test_module_is_importable(self):
        """Module must be importable."""
        from src.frameworks.logging.structured_logger import setup_logging

        assert setup_logging is not None

    def test_get_logger_is_importable(self):
        """get_logger function must be importable."""
        from src.frameworks.logging.structured_logger import get_logger

        assert get_logger is not None


class TestSetupLogging:
    """Test the setup_logging function configures structlog properly."""

    def test_setup_logging_returns_none(self):
        """setup_logging should configure logging (return None)."""
        from src.frameworks.logging.structured_logger import setup_logging

        result = setup_logging()
        assert result is None

    def test_setup_logging_accepts_log_level(self):
        """setup_logging should accept a log_level parameter."""
        from src.frameworks.logging.structured_logger import setup_logging

        setup_logging(log_level="DEBUG")

    def test_setup_logging_accepts_log_format(self):
        """setup_logging should accept a log_format parameter."""
        from src.frameworks.logging.structured_logger import setup_logging

        setup_logging(log_format="json")

    def test_setup_logging_sets_root_log_level(self):
        """setup_logging should set the root logger level."""
        from src.frameworks.logging.structured_logger import setup_logging

        setup_logging(log_level="WARNING")
        root_logger = logging.getLogger()
        assert root_logger.level == logging.WARNING


class TestGetLogger:
    """Test the get_logger function."""

    def test_get_logger_returns_bound_logger(self):
        """get_logger must return a structlog BoundLogger."""
        from src.frameworks.logging.structured_logger import get_logger, setup_logging

        setup_logging()
        logger = get_logger("test.module")
        assert logger is not None

    def test_get_logger_with_name(self):
        """get_logger must accept a module name."""
        from src.frameworks.logging.structured_logger import get_logger, setup_logging

        setup_logging()
        logger = get_logger("my.module.name")
        assert logger is not None

    def test_logger_has_standard_methods(self):
        """Logger must have info, warning, error, debug, critical methods."""
        from src.frameworks.logging.structured_logger import get_logger, setup_logging

        setup_logging()
        logger = get_logger("test")
        assert callable(getattr(logger, "info", None))
        assert callable(getattr(logger, "warning", None))
        assert callable(getattr(logger, "error", None))
        assert callable(getattr(logger, "debug", None))


def _make_json_handler(stream: StringIO) -> logging.Handler:
    """Create a handler with structlog JSON formatter for testing."""
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    handler.setLevel(logging.DEBUG)
    return handler


class TestJSONOutput:
    """Test that log output is valid JSON with required fields."""

    @pytest.fixture(autouse=True)
    def _setup_logging(self):
        """Set up logging for each test."""
        from src.frameworks.logging.structured_logger import setup_logging

        setup_logging(log_level="DEBUG", log_format="json")

    def test_json_log_output(self):
        """Log output must be valid JSON."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.json_output")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.json_output")
        logger.info("test message")

        output = stream.getvalue().strip()
        assert output, "Log output must not be empty"

        parsed = json.loads(output)
        assert isinstance(parsed, dict)

    def test_json_log_contains_timestamp(self):
        """JSON log must contain a timestamp field."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.timestamp")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.timestamp")
        logger.info("timestamp test")

        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert "timestamp" in parsed, "JSON log must contain 'timestamp'"

    def test_json_log_contains_level(self):
        """JSON log must contain a level field."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.level")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.level")
        logger.info("level test")

        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert "level" in parsed, "JSON log must contain 'level'"
        assert parsed["level"].lower() == "info"

    def test_json_log_contains_event(self):
        """JSON log must contain an event/message field."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.event")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.event")
        logger.info("my event message")

        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert "event" in parsed, "JSON log must contain 'event'"
        assert parsed["event"] == "my event message"

    def test_json_log_contains_logger_name(self):
        """JSON log must contain the logger name."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.logger_name")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.logger_name")
        logger.info("logger name test")

        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert "logger" in parsed, "JSON log must contain 'logger'"
        assert parsed["logger"] == "test.logger_name"


class TestContextBinding:
    """Test that context information can be bound to loggers."""

    @pytest.fixture(autouse=True)
    def _setup_logging(self):
        """Set up logging for each test."""
        from src.frameworks.logging.structured_logger import setup_logging

        setup_logging(log_level="DEBUG", log_format="json")

    def test_bind_context(self):
        """Logger must support binding context key-value pairs."""
        from src.frameworks.logging.structured_logger import get_logger

        stream = StringIO()
        stdlib_logger = logging.getLogger("test.context")
        stdlib_logger.handlers = [_make_json_handler(stream)]
        stdlib_logger.setLevel(logging.DEBUG)
        stdlib_logger.propagate = False

        logger = get_logger("test.context")
        bound_logger = logger.bind(request_id="abc-123", user="admin")
        bound_logger.info("context test")

        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert parsed.get("request_id") == "abc-123"
        assert parsed.get("user") == "admin"
