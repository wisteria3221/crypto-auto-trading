"""
Tests for Docker environment setup.
TDD Phase 1: RED - Tests for Task 1.3.
Verifies Dockerfile, docker-compose.yml, and .gitignore.
"""
import pytest
from pathlib import Path


PROJECT_ROOT = Path(__file__).parent.parent


class TestDockerfile:
    """Test that Dockerfile exists and has correct structure."""

    def test_dockerfile_exists(self):
        """docker/Dockerfile must exist."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        assert dockerfile_path.is_file(), "docker/Dockerfile must exist"

    def test_dockerfile_uses_python(self):
        """Dockerfile should use a Python base image."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "python" in content.lower(), "Dockerfile must use a Python base image"

    def test_dockerfile_has_workdir(self):
        """Dockerfile should set a working directory."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "WORKDIR" in content, "Dockerfile must set WORKDIR"

    def test_dockerfile_copies_requirements(self):
        """Dockerfile should copy project files."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "COPY" in content, "Dockerfile must COPY project files"

    def test_dockerfile_installs_dependencies(self):
        """Dockerfile should install Python dependencies."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "pip install" in content or "pip3 install" in content, \
            "Dockerfile must install Python dependencies"

    def test_dockerfile_exposes_port(self):
        """Dockerfile should expose application port."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "EXPOSE" in content, "Dockerfile must EXPOSE application port"

    def test_dockerfile_has_entrypoint_or_cmd(self):
        """Dockerfile should have CMD or ENTRYPOINT."""
        dockerfile_path = PROJECT_ROOT / "docker" / "Dockerfile"
        content = dockerfile_path.read_text()
        assert "CMD" in content or "ENTRYPOINT" in content, \
            "Dockerfile must have CMD or ENTRYPOINT"


class TestDockerCompose:
    """Test that docker-compose.yml exists and has required services."""

    def test_docker_compose_exists(self):
        """docker/docker-compose.yml must exist."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        assert compose_path.is_file(), "docker/docker-compose.yml must exist"

    def test_docker_compose_has_services(self):
        """docker-compose.yml must define services."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "services:" in content, "docker-compose.yml must define services"

    def test_docker_compose_has_postgres(self):
        """docker-compose.yml must include PostgreSQL + TimescaleDB service."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "timescale" in content.lower() or "postgres" in content.lower(), \
            "docker-compose.yml must include PostgreSQL/TimescaleDB"

    def test_docker_compose_has_redis(self):
        """docker-compose.yml must include Redis service."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "redis" in content.lower(), \
            "docker-compose.yml must include Redis service"

    def test_docker_compose_has_backend_app(self):
        """docker-compose.yml must include backend application service."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        # Should reference the backend app (either 'app', 'backend', or 'api')
        assert "app" in content.lower() or "backend" in content.lower() or "api" in content.lower(), \
            "docker-compose.yml must include a backend application service"

    def test_docker_compose_has_volumes(self):
        """docker-compose.yml should define volumes for data persistence."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "volumes:" in content, \
            "docker-compose.yml must define volumes for data persistence"

    def test_docker_compose_has_networks(self):
        """docker-compose.yml should define a network."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "networks:" in content, \
            "docker-compose.yml should define networks"

    def test_docker_compose_has_environment_vars(self):
        """docker-compose.yml should reference environment variables."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "environment:" in content or "env_file:" in content, \
            "docker-compose.yml must configure environment variables"

    def test_docker_compose_has_depends_on(self):
        """docker-compose.yml backend should depend on db and redis."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "depends_on:" in content, \
            "docker-compose.yml must define service dependencies"

    def test_docker_compose_has_healthcheck(self):
        """docker-compose.yml should include health checks for services."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "healthcheck:" in content, \
            "docker-compose.yml should include health checks"

    def test_docker_compose_has_restart_policy(self):
        """docker-compose.yml should define restart policies for VPS deployment."""
        compose_path = PROJECT_ROOT / "docker" / "docker-compose.yml"
        content = compose_path.read_text()
        assert "restart:" in content, \
            "docker-compose.yml should define restart policies"


class TestGitignore:
    """Test that .gitignore contains Docker and security entries."""

    def test_gitignore_exists(self):
        """.gitignore must exist."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        assert gitignore_path.is_file(), ".gitignore must exist"

    def test_gitignore_excludes_env_file(self):
        """.gitignore must exclude .env files."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = gitignore_path.read_text()
        assert ".env" in content, ".gitignore must exclude .env files"

    def test_gitignore_excludes_pycache(self):
        """.gitignore must exclude __pycache__ directories."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = gitignore_path.read_text()
        assert "__pycache__" in content, ".gitignore must exclude __pycache__"

    def test_gitignore_excludes_venv(self):
        """.gitignore must exclude virtual environments."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = gitignore_path.read_text()
        assert "venv" in content.lower() or ".venv" in content, \
            ".gitignore must exclude virtual environments"

    def test_gitignore_excludes_credentials(self):
        """.gitignore must exclude credential files."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = gitignore_path.read_text()
        assert "credentials" in content.lower() or "*.pem" in content or "*.key" in content, \
            ".gitignore must exclude credential files"

    def test_gitignore_excludes_docker_data(self):
        """.gitignore must exclude Docker persistent data."""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        content = gitignore_path.read_text()
        assert "postgres_data" in content or "docker_data" in content or "data/" in content, \
            ".gitignore must exclude database persistent data"
