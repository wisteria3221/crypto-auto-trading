"""
Tests for project setup and configuration.
TDD Phase 1: RED - Tests for project foundation setup.
"""
import os
import tomli
import pytest
from pathlib import Path


class TestProjectSetup:
    """Test project foundation setup requirements."""

    def test_pyproject_toml_exists(self):
        """pyproject.toml should exist at project root."""
        pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
        assert pyproject_path.exists(), "pyproject.toml must exist"

    def test_pyproject_toml_has_project_metadata(self):
        """pyproject.toml should have basic project metadata."""
        pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
        with open(pyproject_path, "rb") as f:
            config = tomli.load(f)

        assert "project" in config, "project section must exist"
        assert "name" in config["project"], "project name must be defined"
        assert "version" in config["project"], "project version must be defined"
        assert config["project"]["name"] == "crypto-auto-trading"

    def test_pyproject_toml_has_required_dependencies(self):
        """pyproject.toml should define all required dependencies."""
        pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
        with open(pyproject_path, "rb") as f:
            config = tomli.load(f)

        assert "project" in config
        assert "dependencies" in config["project"]

        required_deps = [
            "ccxt",
            "pandas-ta",
            "pandas",
            "numpy",
            "fastapi",
            "uvicorn",
            "asyncpg",
            "redis",
            "cryptography",
            "pydantic-settings",
            "structlog",
            "pyjwt",
            "alembic",
            "pytest",
            "pytest-asyncio",
            "aiohttp",
            "msgpack",
        ]

        dependencies = config["project"]["dependencies"]
        dep_names = [dep.split("[")[0].split(">=")[0].split("==")[0] for dep in dependencies]

        for required_dep in required_deps:
            assert any(required_dep == name for name in dep_names), \
                f"Required dependency '{required_dep}' must be in dependencies"

    def test_pyproject_toml_has_build_system(self):
        """pyproject.toml should define build system."""
        pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
        with open(pyproject_path, "rb") as f:
            config = tomli.load(f)

        assert "build-system" in config, "build-system must be defined"
        assert "requires" in config["build-system"]
        assert "build-backend" in config["build-system"]

    def test_env_example_exists(self):
        """.env.example should exist at project root."""
        env_example_path = Path(__file__).parent.parent / ".env.example"
        assert env_example_path.exists(), ".env.example must exist"

    def test_env_example_has_required_variables(self):
        """.env.example should contain all required environment variables."""
        env_example_path = Path(__file__).parent.parent / ".env.example"

        with open(env_example_path, "r") as f:
            content = f.read()

        # Based on requirements 9 (Security) and 10 (Configuration)
        required_vars = [
            "DATABASE_URL",
            "REDIS_URL",
            "ENCRYPTION_KEY",
            "JWT_SECRET",
            "JWT_ALGORITHM",
            "LOG_LEVEL",
            # Exchange configuration
            "EXCHANGE_NAME",
            "EXCHANGE_API_KEY",
            "EXCHANGE_API_SECRET",
            # Risk management
            "MAX_DAILY_LOSS",
            "MAX_POSITION_SIZE",
            # Optional notification
            "SLACK_WEBHOOK_URL",
        ]

        for var in required_vars:
            assert var in content, f"Environment variable '{var}' must be in .env.example"

    def test_env_example_has_secure_defaults(self):
        """.env.example should not contain actual secrets."""
        env_example_path = Path(__file__).parent.parent / ".env.example"

        with open(env_example_path, "r") as f:
            content = f.read()

        # Ensure no real secrets are committed
        dangerous_patterns = [
            "sk_live_",
            "pk_live_",
            "-----BEGIN PRIVATE KEY-----",
        ]

        for pattern in dangerous_patterns:
            assert pattern not in content, \
                f"Dangerous pattern '{pattern}' must not be in .env.example"

    def test_env_example_has_comments(self):
        """.env.example should have helpful comments."""
        env_example_path = Path(__file__).parent.parent / ".env.example"

        with open(env_example_path, "r") as f:
            content = f.read()

        # Should have at least some comments
        comment_lines = [line for line in content.split("\n") if line.strip().startswith("#")]
        assert len(comment_lines) >= 5, ".env.example should have explanatory comments"
