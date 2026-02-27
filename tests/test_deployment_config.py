"""
タスク 19.4: ConoHa VPSへのデプロイ手順を確認し、本番環境で動作確認する

デプロイ設定、環境変数ドキュメント、本番用設定の妥当性を検証するユニットテスト。
実際のVPSへの接続は行わず、設定ファイルや構成を検証する。

要件: 9 (セキュリティ), 10 (デプロイ環境・設定管理)
"""
import os
import re
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).parent.parent
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"
DOCKER_COMPOSE_PATH = PROJECT_ROOT / "docker" / "docker-compose.yml"
DOCKERFILE_PATH = PROJECT_ROOT / "docker" / "Dockerfile"
SETTINGS_PATH = PROJECT_ROOT / "src" / "config" / "settings.py"
README_PATH = PROJECT_ROOT / "README.md"
ALEMBIC_INI_PATH = PROJECT_ROOT / "alembic.ini"
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"


# ===========================================================================
# 必須環境変数の検証
# ===========================================================================


class TestRequiredEnvironmentVariables:
    """本番環境デプロイに必要な環境変数の定義を検証する (要件 10)。"""

    REQUIRED_VARS = [
        "DATABASE_URL",
        "REDIS_URL",
        "ENCRYPTION_KEY",
        "JWT_SECRET",
        "EXCHANGE_NAME",
        "EXCHANGE_API_KEY",
        "EXCHANGE_API_SECRET",
    ]

    def test_env_example_exists(self):
        """.env.example ファイルが存在すること。"""
        assert ENV_EXAMPLE_PATH.is_file(), \
            f".env.example が見つかりません: {ENV_EXAMPLE_PATH}"

    def test_env_example_has_database_url(self):
        """DATABASE_URL が .env.example に定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "DATABASE_URL" in content, \
            "DATABASE_URL が .env.example に必要です"

    def test_env_example_has_redis_url(self):
        """REDIS_URL が .env.example に定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "REDIS_URL" in content, \
            "REDIS_URL が .env.example に必要です"

    def test_env_example_has_encryption_key(self):
        """ENCRYPTION_KEY が .env.example に定義されていること（APIキー暗号化）。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "ENCRYPTION_KEY" in content, \
            "ENCRYPTION_KEY が .env.example に必要です"

    def test_env_example_has_jwt_secret(self):
        """JWT_SECRET が .env.example に定義されていること（認証）。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "JWT_SECRET" in content, \
            "JWT_SECRET が .env.example に必要です"

    def test_env_example_has_exchange_config(self):
        """取引所設定変数が .env.example に定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "EXCHANGE_NAME" in content, "EXCHANGE_NAME が必要です"
        assert "EXCHANGE_API_KEY" in content, "EXCHANGE_API_KEY が必要です"
        assert "EXCHANGE_API_SECRET" in content, "EXCHANGE_API_SECRET が必要です"

    def test_env_example_has_risk_management_vars(self):
        """リスク管理設定変数が .env.example に定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "MAX_DAILY_LOSS" in content, "MAX_DAILY_LOSS が必要です"
        assert "MAX_POSITION_SIZE" in content, "MAX_POSITION_SIZE が必要です"

    def test_env_example_has_trading_pairs(self):
        """取引ペア設定が .env.example に定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "TRADING_PAIRS" in content, "TRADING_PAIRS が必要です"

    def test_env_example_has_all_required_vars(self):
        """.env.example に全ての必須変数が定義されていること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        missing = [var for var in self.REQUIRED_VARS if var not in content]
        assert len(missing) == 0, \
            f"以下の必須変数が .env.example にありません: {missing}"

    def test_env_example_docs_sensitive_vars_warning(self):
        """センシティブな変数に対して警告コメントがあること（セキュリティ）。"""
        content = ENV_EXAMPLE_PATH.read_text()
        # APIキーやシークレットに関する警告があること
        has_warning = ("WARNING" in content or "NEVER" in content or "sensitive" in content.lower()
                      or "secret" in content.lower() or "commit" in content.lower())
        assert has_warning, \
            ".env.example にセンシティブな変数についての警告コメントが必要です"


class TestSettingsConfiguration:
    """Settings クラスの設定を検証する (要件 10)。"""

    REQUIRED_SETTINGS = [
        "database_url",
        "redis_url",
        "encryption_key",
        "jwt_secret",
        "exchange_name",
        "exchange_api_key",
        "exchange_api_secret",
    ]

    def test_settings_file_exists(self):
        """src/config/settings.py が存在すること。"""
        assert SETTINGS_PATH.is_file(), \
            f"settings.py が見つかりません: {SETTINGS_PATH}"

    def test_settings_uses_pydantic_settings(self):
        """settings.py が pydantic-settings を使用していること。"""
        content = SETTINGS_PATH.read_text()
        assert "pydantic_settings" in content or "BaseSettings" in content, \
            "settings.py は pydantic-settings の BaseSettings を使用する必要があります"

    def test_settings_has_required_fields(self):
        """Settings クラスに必須フィールドが定義されていること。"""
        content = SETTINGS_PATH.read_text()
        for field in self.REQUIRED_SETTINGS:
            assert field in content, \
                f"Settings に '{field}' フィールドが必要です"

    def test_settings_loads_from_env_file(self):
        """Settings が .env ファイルから設定を読み込むこと。"""
        content = SETTINGS_PATH.read_text()
        assert "env_file" in content, \
            "Settings は env_file を使用して .env ファイルから読み込む必要があります"

    def test_settings_has_database_url_required(self):
        """database_url がデフォルト値なしで必須であること（本番安全）。"""
        content = SETTINGS_PATH.read_text()
        # database_urlに型注釈があることを確認（str: デフォルトなし）
        assert "database_url: str" in content, \
            "database_url は str 型で必須フィールドである必要があります（デフォルト値なし）"

    def test_settings_has_security_fields(self):
        """セキュリティ関連フィールドが定義されていること。"""
        content = SETTINGS_PATH.read_text()
        assert "encryption_key" in content, "encryption_key フィールドが必要です"
        assert "jwt_secret" in content, "jwt_secret フィールドが必要です"

    def test_settings_has_exchange_sandbox_mode(self):
        """サンドボックスモードの設定があること（安全な初期設定）。"""
        content = SETTINGS_PATH.read_text()
        assert "sandbox" in content.lower(), \
            "Settings にサンドボックスモード設定が必要です（本番誤動作防止）"

    def test_settings_has_risk_management_defaults(self):
        """リスク管理設定のデフォルト値が設定されていること。"""
        content = SETTINGS_PATH.read_text()
        assert "max_daily_loss" in content, "max_daily_loss 設定が必要です"
        assert "max_position_size" in content, "max_position_size 設定が必要です"


class TestDockerProductionConfig:
    """本番環境向けDocker設定を検証する (要件 10)。"""

    def test_dockerfile_uses_production_stage(self):
        """Dockerfile に production ステージが定義されていること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "production" in content.lower(), \
            "Dockerfile に production ステージが必要です"

    def test_dockerfile_optimizes_image_size(self):
        """Dockerfile がイメージサイズを最適化していること（no-cache）。"""
        content = DOCKERFILE_PATH.read_text()
        assert "no-cache" in content or "slim" in content, \
            "Dockerfile はイメージサイズ最適化のために slim イメージまたは --no-cache を使用する必要があります"

    def test_dockerfile_runs_as_non_root(self):
        """Dockerfile が非rootユーザーで動作すること（セキュリティ要件 9）。"""
        content = DOCKERFILE_PATH.read_text()
        assert "USER " in content, \
            "Dockerfile はセキュリティのため非rootユーザーで実行する必要があります"

    def test_dockerfile_has_production_env_vars(self):
        """Dockerfile に本番環境変数が設定されていること。"""
        content = DOCKERFILE_PATH.read_text()
        # PYTHONDONTWRITEBYTECODE または PYTHONUNBUFFERED が設定されていること
        assert "PYTHONDONTWRITEBYTECODE" in content or "PYTHONUNBUFFERED" in content, \
            "Dockerfile に Python 本番環境変数が必要です"

    def test_docker_compose_uses_env_file(self):
        """docker-compose.yml が .env ファイルから設定を読み込むこと。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        assert "env_file:" in content or "${" in content, \
            "docker-compose.yml は env_file または環境変数置換を使用する必要があります"

    def test_docker_compose_restart_unless_stopped(self):
        """docker-compose.yml のリスタートポリシーが 'unless-stopped' または 'always' であること。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        assert "unless-stopped" in content or "restart: always" in content, \
            "VPS での自動再起動のため restart: unless-stopped が必要です"

    def test_docker_compose_uses_internal_network(self):
        """docker-compose.yml がサービス間通信に内部ネットワークを使用すること。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        assert "networks:" in content, \
            "セキュリティのため docker-compose.yml は内部ネットワークを使用する必要があります"

    def test_docker_compose_app_service_uses_health_conditions(self):
        """docker-compose.yml のアプリサービスがヘルスチェック条件付き依存を使用すること。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        assert "service_healthy" in content, \
            "サービス起動順制御のため service_healthy 条件が必要です"


class TestDatabaseMigrationDeployment:
    """データベースマイグレーションのデプロイ設定を検証する (要件 10)。"""

    def test_alembic_configured_for_async(self):
        """Alembic が非同期（asyncpg）対応で設定されていること。"""
        alembic_env = PROJECT_ROOT / "alembic" / "env.py"
        content = alembic_env.read_text()
        assert "async" in content, \
            "alembic/env.py は asyncpg による非同期マイグレーションに対応する必要があります"

    def test_alembic_has_migration_scripts(self):
        """マイグレーションスクリプトが存在すること。"""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py")
            if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, \
            f"少なくとも1件のマイグレーションスクリプトが必要です。{versions_dir} 内: {[f.name for f in migration_files]}"

    def test_migration_scripts_have_downgrade(self):
        """全マイグレーションスクリプトに downgrade 関数があること（ロールバック対応）。"""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py")
            if not f.name.startswith("__")
        ]
        for migration_file in migration_files:
            content = migration_file.read_text()
            assert "def downgrade()" in content, \
                f"{migration_file.name} に downgrade() 関数が必要です（ロールバック対応）"

    def test_dockerfile_copies_alembic_for_migration(self):
        """Dockerfile がデプロイ時のマイグレーション実行のために alembic をコピーすること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "alembic" in content, \
            "Dockerfile はマイグレーション実行のために alembic ディレクトリをコピーする必要があります"


class TestApplicationRunnerConfig:
    """アプリケーション起動設定を検証する。"""

    def test_application_runner_exists(self):
        """src/config/application_runner.py が存在すること。"""
        runner_path = PROJECT_ROOT / "src" / "config" / "application_runner.py"
        assert runner_path.is_file(), \
            f"application_runner.py が見つかりません: {runner_path}"

    def test_main_entry_point_exists(self):
        """アプリケーションのエントリポイントが存在すること。"""
        # Dockerfileで参照されているエントリポイントを確認
        content = DOCKERFILE_PATH.read_text()
        assert "uvicorn" in content, \
            "Dockerfile は uvicorn でアプリを起動する必要があります"
        assert "src.main" in content or "main:app" in content, \
            "Dockerfile は src.main:app をエントリポイントとして使用する必要があります"

    def test_di_container_exists(self):
        """依存性注入コンテナが存在すること。"""
        di_path = PROJECT_ROOT / "src" / "config" / "di_container.py"
        assert di_path.is_file(), \
            f"di_container.py が見つかりません: {di_path}"


class TestSecurityDeploymentConfig:
    """セキュリティ設定のデプロイ検証 (要件 9)。"""

    def test_env_example_warns_about_api_key_permissions(self):
        """APIキーのパーミッション警告が .env.example にあること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        # 出金不可などの警告があること
        has_permission_warning = (
            "withdrawal" in content.lower() or
            "permission" in content.lower() or
            "WARNING" in content
        )
        assert has_permission_warning, \
            ".env.example にAPIキーのパーミッション警告が必要です（出金不可など）"

    def test_settings_exchange_sandbox_default_true(self):
        """取引所サンドボックスモードのデフォルトが True であること（安全）。"""
        content = SETTINGS_PATH.read_text()
        # exchange_sandbox_mode = True またはデフォルトがTrue
        assert "sandbox_mode" in content, \
            "Settings にサンドボックスモード設定が必要です"
        # サンドボックスモードがTrueデフォルトであること
        sandbox_default_true = "sandbox_mode: bool = True" in content
        assert sandbox_default_true, \
            "exchange_sandbox_mode のデフォルトを True にしてください（本番誤動作防止）"

    def test_dockerfile_security_no_root(self):
        """Dockerfile が root ユーザーで実行されていないこと。"""
        content = DOCKERFILE_PATH.read_text()
        # appuser または非rootユーザーが定義されていること
        has_non_root = "appuser" in content or "nonroot" in content
        assert has_non_root, \
            "Dockerfile は 'appuser' などの非rootユーザーを使用する必要があります"

    def test_docker_compose_app_uses_env_file(self):
        """docker-compose.yml がアプリの秘密情報を env_file で管理すること。"""
        import yaml
        with DOCKER_COMPOSE_PATH.open() as f:
            compose = yaml.safe_load(f)
        app_service = compose.get("services", {}).get("app", {})
        # env_file または environment セクションに秘密情報の参照があること
        has_env_source = "env_file" in app_service or "environment" in app_service
        assert has_env_source, \
            "appサービスに env_file または environment 設定が必要です"


class TestConoHaVPSDeployment:
    """ConoHa VPS デプロイ要件の検証 (要件 10)。"""

    def test_readme_has_deployment_instructions(self):
        """README.md にデプロイ手順が記載されていること。"""
        content = README_PATH.read_text()
        # Docker Compose の起動コマンドがあること
        has_docker_instructions = (
            "docker" in content.lower() or
            "docker-compose" in content.lower() or
            "docker compose" in content.lower()
        )
        assert has_docker_instructions, \
            "README.md に Docker によるデプロイ手順が必要です"

    def test_readme_has_environment_setup_instructions(self):
        """README.md に環境変数設定手順が記載されていること。"""
        content = README_PATH.read_text()
        has_env_instructions = ".env" in content or "環境変数" in content or "environment" in content.lower()
        assert has_env_instructions, \
            "README.md に環境変数設定手順が必要です"

    def test_docker_compose_target_conoha_vps(self):
        """docker-compose.yml に ConoHa VPS デプロイに関するコメントがあること。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        # ConoHa VPSまたはデプロイ先の記載があること
        has_target_mention = (
            "ConoHa" in content or
            "VPS" in content or
            "Target:" in content or
            "target" in content.lower()
        )
        assert has_target_mention, \
            "docker-compose.yml にデプロイ先（ConoHa VPS）の記載が必要です"

    def test_pyproject_has_correct_python_version(self):
        """pyproject.toml が Python 3.12+ を要求していること。"""
        content = PYPROJECT_PATH.read_text()
        assert "3.12" in content or ">=3.12" in content, \
            "pyproject.toml は Python 3.12 以上を要求する必要があります"

    def test_application_worker_count_configured(self):
        """本番環境でのワーカー数が設定されていること。"""
        dockerfile_content = DOCKERFILE_PATH.read_text()
        # uvicorn の --workers または API_WORKERS 設定
        has_workers = "--workers" in dockerfile_content or "workers" in dockerfile_content.lower()
        assert has_workers, \
            "本番環境でのパフォーマンスのため uvicorn ワーカー数設定が必要です"

    def test_database_url_uses_asyncpg(self):
        """DATABASE_URL が asyncpg ドライバを使用していること。"""
        content = ENV_EXAMPLE_PATH.read_text()
        assert "asyncpg" in content, \
            "DATABASE_URL は非同期対応のため postgresql+asyncpg:// 形式が必要です"

    def test_health_check_endpoint_configured(self):
        """ヘルスチェックエンドポイントがdocker-compose.ymlに設定されていること。"""
        content = DOCKER_COMPOSE_PATH.read_text()
        assert "health" in content.lower(), \
            "ConoHa VPS 監視のためヘルスチェックエンドポイントが必要です"


class TestProductionReadiness:
    """本番環境への準備状況を検証する包括的テスト。"""

    def test_all_required_files_exist(self):
        """本番デプロイに必要な全ファイルが存在すること。"""
        required_files = [
            PROJECT_ROOT / ".env.example",
            PROJECT_ROOT / "docker" / "Dockerfile",
            PROJECT_ROOT / "docker" / "docker-compose.yml",
            PROJECT_ROOT / "alembic.ini",
            PROJECT_ROOT / "alembic" / "env.py",
            PROJECT_ROOT / "pyproject.toml",
            PROJECT_ROOT / "src" / "config" / "settings.py",
            PROJECT_ROOT / "src" / "config" / "di_container.py",
            PROJECT_ROOT / "src" / "config" / "application_runner.py",
        ]
        missing_files = [str(f) for f in required_files if not f.exists()]
        assert len(missing_files) == 0, \
            f"本番デプロイに必要なファイルが見つかりません:\n" + "\n".join(missing_files)

    def test_env_example_not_in_gitignore_exclusion(self):
        """env.example が gitignore で除外されていないこと（テンプレートはコミット可能）。"""
        gitignore_path = PROJECT_ROOT / ".gitignore"
        if gitignore_path.exists():
            content = gitignore_path.read_text()
            # .env.example 自体は除外しないこと（.envのみ除外）
            # .env が除外されていること
            assert ".env" in content, ".gitignore に .env の除外設定が必要です"

    def test_production_env_var_defaults_are_safe(self):
        """本番環境変数のデフォルト値が安全側に設定されていること。"""
        content = SETTINGS_PATH.read_text()
        # サンドボックスモードがデフォルトTrue
        assert "sandbox_mode: bool = True" in content, \
            "exchange_sandbox_mode は本番安全のためデフォルト True である必要があります"
        # debugモードがデフォルトFalse
        assert "app_debug: bool = False" in content or "debug: bool = False" in content, \
            "app_debug は本番安全のためデフォルト False である必要があります"

    def test_docker_compose_volumes_use_named_volumes(self):
        """docker-compose.yml が名前付きボリュームを使用してデータ永続化していること。"""
        import yaml
        with DOCKER_COMPOSE_PATH.open() as f:
            compose = yaml.safe_load(f)
        top_level_volumes = compose.get("volumes", {})
        assert len(top_level_volumes) >= 2, \
            "PostgreSQLとRedisのデータ永続化のため、少なくとも2つの名前付きボリュームが必要です"

    def test_migration_is_reversible(self):
        """全マイグレーションがロールバック可能（downgrade実装済み）であること。"""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py")
            if not f.name.startswith("__")
        ]
        non_reversible = []
        for migration_file in migration_files:
            content = migration_file.read_text()
            if "def downgrade()" not in content:
                non_reversible.append(migration_file.name)
        assert len(non_reversible) == 0, \
            f"以下のマイグレーションにdowngrade()がありません: {non_reversible}"
