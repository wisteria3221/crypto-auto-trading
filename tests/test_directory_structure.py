"""
Tests for clean architecture directory structure.
TDD Phase 1: RED - Tests for Task 1.2.
Verifies the clean architecture directory layout under src/ with __init__.py files.
"""
import pytest
from pathlib import Path


# Project root
PROJECT_ROOT = Path(__file__).parent.parent


class TestCleanArchitectureDirectoryStructure:
    """Test that clean architecture directory structure exists under src/."""

    # All required directories under src/
    REQUIRED_DIRECTORIES = [
        "src",
        "src/domain",
        "src/domain/entities",
        "src/domain/value_objects",
        "src/domain/events",
        "src/domain/exceptions",
        "src/use_cases",
        "src/use_cases/interfaces",
        "src/adapters",
        "src/adapters/controllers",
        "src/adapters/presenters",
        "src/adapters/gateways",
        "src/frameworks",
        "src/frameworks/database",
        "src/frameworks/redis",
        "src/frameworks/security",
        "src/frameworks/indicators",
        "src/frameworks/strategies",
        "src/frameworks/logging",
        "src/frameworks/backup",
        "src/config",
    ]

    @pytest.mark.parametrize("directory", REQUIRED_DIRECTORIES)
    def test_directory_exists(self, directory: str):
        """Each required directory must exist."""
        dir_path = PROJECT_ROOT / directory
        assert dir_path.is_dir(), f"Directory '{directory}' must exist"

    @pytest.mark.parametrize("directory", REQUIRED_DIRECTORIES)
    def test_init_py_exists(self, directory: str):
        """Each required directory must have an __init__.py file."""
        init_path = PROJECT_ROOT / directory / "__init__.py"
        assert init_path.is_file(), f"'{directory}/__init__.py' must exist"

    def test_domain_layer_has_all_sublayers(self):
        """Domain layer must have entities, value_objects, events, exceptions."""
        domain_dir = PROJECT_ROOT / "src" / "domain"
        expected_subdirs = ["entities", "value_objects", "events", "exceptions"]
        for subdir in expected_subdirs:
            assert (domain_dir / subdir).is_dir(), \
                f"Domain layer must have '{subdir}' subdirectory"

    def test_adapters_layer_has_all_sublayers(self):
        """Adapters layer must have controllers, presenters, gateways."""
        adapters_dir = PROJECT_ROOT / "src" / "adapters"
        expected_subdirs = ["controllers", "presenters", "gateways"]
        for subdir in expected_subdirs:
            assert (adapters_dir / subdir).is_dir(), \
                f"Adapters layer must have '{subdir}' subdirectory"

    def test_frameworks_layer_has_all_sublayers(self):
        """Frameworks layer must have database, redis, security, indicators, strategies, logging, backup."""
        frameworks_dir = PROJECT_ROOT / "src" / "frameworks"
        expected_subdirs = [
            "database", "redis", "security", "indicators",
            "strategies", "logging", "backup",
        ]
        for subdir in expected_subdirs:
            assert (frameworks_dir / subdir).is_dir(), \
                f"Frameworks layer must have '{subdir}' subdirectory"

    def test_use_cases_layer_has_interfaces(self):
        """Use Cases layer must have interfaces subdirectory."""
        use_cases_dir = PROJECT_ROOT / "src" / "use_cases"
        assert (use_cases_dir / "interfaces").is_dir(), \
            "Use Cases layer must have 'interfaces' subdirectory"

    def test_total_directory_count(self):
        """All required directories must be created (exact count)."""
        existing_count = sum(
            1 for d in self.REQUIRED_DIRECTORIES
            if (PROJECT_ROOT / d).is_dir()
        )
        assert existing_count == len(self.REQUIRED_DIRECTORIES), \
            f"Expected {len(self.REQUIRED_DIRECTORIES)} directories, found {existing_count}"
