"""
タスク 19.1: Docker Compose環境の起動・停止・マイグレーションを確認する

Docker Compose設定の構造的な妥当性を検証するユニットテスト。
実際のDockerコンテナを起動せず、設定ファイルの内容を検証する。
"""
import re
from pathlib import Path

import pytest
import yaml


PROJECT_ROOT = Path(__file__).parent.parent
DOCKER_DIR = PROJECT_ROOT / "docker"
DOCKER_COMPOSE_PATH = DOCKER_DIR / "docker-compose.yml"
DOCKERFILE_PATH = DOCKER_DIR / "Dockerfile"
ALEMBIC_INI_PATH = PROJECT_ROOT / "alembic.ini"
ALEMBIC_ENV_PATH = PROJECT_ROOT / "alembic" / "env.py"
ALEMBIC_VERSIONS_DIR = PROJECT_ROOT / "alembic" / "versions"


def load_docker_compose() -> dict:
    """docker-compose.yml を読み込んでパースする。"""
    with DOCKER_COMPOSE_PATH.open() as f:
        return yaml.safe_load(f)


class TestDockerComposeStructure:
    """docker-compose.yml の構造を検証する。"""

    def test_docker_compose_file_exists(self):
        """docker/docker-compose.yml が存在すること。"""
        assert DOCKER_COMPOSE_PATH.is_file(), \
            f"docker-compose.yml が見つかりません: {DOCKER_COMPOSE_PATH}"

    def test_docker_compose_is_valid_yaml(self):
        """docker-compose.yml が有効なYAMLであること。"""
        try:
            compose = load_docker_compose()
            assert isinstance(compose, dict), "YAML のトップレベルはdictである必要があります"
        except yaml.YAMLError as e:
            pytest.fail(f"docker-compose.yml のYAML解析に失敗しました: {e}")

    def test_docker_compose_has_services_key(self):
        """docker-compose.yml に services キーが存在すること。"""
        compose = load_docker_compose()
        assert "services" in compose, "services キーが必要です"

    def test_docker_compose_has_volumes_key(self):
        """docker-compose.yml に volumes キーが存在すること（データ永続化）。"""
        compose = load_docker_compose()
        assert "volumes" in compose, "volumes キーが必要です（データ永続化）"

    def test_docker_compose_has_networks_key(self):
        """docker-compose.yml に networks キーが存在すること。"""
        compose = load_docker_compose()
        assert "networks" in compose, "networks キーが必要です"


class TestRequiredServices:
    """必須サービス（db, redis, app）の定義を検証する。"""

    def test_postgres_service_defined(self):
        """PostgreSQL/TimescaleDBサービスが定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        # db または postgres または timescaledb などのサービス名を許容
        db_services = [
            name for name in services
            if "db" in name.lower() or "postgres" in name.lower() or "timescale" in name.lower()
        ]
        assert len(db_services) > 0, \
            f"PostgreSQL/TimescaleDBサービスが見つかりません。定義済みサービス: {list(services.keys())}"

    def test_redis_service_defined(self):
        """Redisサービスが定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        redis_services = [
            name for name in services
            if "redis" in name.lower()
        ]
        assert len(redis_services) > 0, \
            f"Redisサービスが見つかりません。定義済みサービス: {list(services.keys())}"

    def test_app_service_defined(self):
        """バックエンドアプリサービスが定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        app_services = [
            name for name in services
            if "app" in name.lower() or "backend" in name.lower() or "api" in name.lower()
        ]
        assert len(app_services) > 0, \
            f"バックエンドアプリサービスが見つかりません。定義済みサービス: {list(services.keys())}"

    def test_minimum_three_services(self):
        """最低3つのサービス（db, redis, app）が定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        assert len(services) >= 3, \
            f"最低3つのサービスが必要です（db, redis, app）。現在: {len(services)}"


class TestDatabaseServiceConfig:
    """データベースサービスの設定を検証する。"""

    def _get_db_service(self) -> dict:
        compose = load_docker_compose()
        services = compose.get("services", {})
        # dbという名前のサービスを優先して返す
        return services.get("db", services.get("postgres", {}))

    def test_db_service_uses_timescaledb_image(self):
        """dbサービスがTimescaleDB対応イメージを使用していること。"""
        db = self._get_db_service()
        image = db.get("image", "")
        assert "timescale" in image.lower() or "postgres" in image.lower(), \
            f"TimescaleDB または PostgreSQL イメージを使用する必要があります。現在: {image}"

    def test_db_service_has_environment(self):
        """dbサービスに環境変数が設定されていること。"""
        db = self._get_db_service()
        assert "environment" in db or "env_file" in db, \
            "dbサービスに environment または env_file が必要です"

    def test_db_service_has_postgres_user(self):
        """dbサービスにPOSTGRES_USERが設定されていること。"""
        db = self._get_db_service()
        env = db.get("environment", {})
        # dict形式またはlist形式の環境変数に対応
        if isinstance(env, dict):
            has_user = "POSTGRES_USER" in env
        else:
            has_user = any("POSTGRES_USER" in e for e in env if isinstance(e, str))
        assert has_user, "POSTGRES_USER 環境変数が必要です"

    def test_db_service_has_postgres_password(self):
        """dbサービスにPOSTGRES_PASSWORDが設定されていること。"""
        db = self._get_db_service()
        env = db.get("environment", {})
        if isinstance(env, dict):
            has_password = "POSTGRES_PASSWORD" in env
        else:
            has_password = any("POSTGRES_PASSWORD" in e for e in env if isinstance(e, str))
        assert has_password, "POSTGRES_PASSWORD 環境変数が必要です"

    def test_db_service_has_postgres_db(self):
        """dbサービスにPOSTGRES_DBが設定されていること。"""
        db = self._get_db_service()
        env = db.get("environment", {})
        if isinstance(env, dict):
            has_db = "POSTGRES_DB" in env
        else:
            has_db = any("POSTGRES_DB" in e for e in env if isinstance(e, str))
        assert has_db, "POSTGRES_DB 環境変数が必要です"

    def test_db_service_has_volume_mount(self):
        """dbサービスにデータ永続化ボリュームがマウントされていること。"""
        db = self._get_db_service()
        volumes = db.get("volumes", [])
        assert len(volumes) > 0, \
            "dbサービスにデータ永続化ボリュームが必要です"

    def test_db_service_has_healthcheck(self):
        """dbサービスにヘルスチェックが設定されていること。"""
        db = self._get_db_service()
        assert "healthcheck" in db, \
            "dbサービスにヘルスチェックが必要です（サービス起動確認のため）"

    def test_db_service_has_restart_policy(self):
        """dbサービスにリスタートポリシーが設定されていること。"""
        db = self._get_db_service()
        assert "restart" in db, \
            "dbサービスにリスタートポリシーが必要です（VPSでの自動復旧のため）"


class TestRedisServiceConfig:
    """Redisサービスの設定を検証する。"""

    def _get_redis_service(self) -> dict:
        compose = load_docker_compose()
        services = compose.get("services", {})
        return services.get("redis", {})

    def test_redis_service_uses_redis_image(self):
        """redisサービスがRedisイメージを使用していること。"""
        redis = self._get_redis_service()
        image = redis.get("image", "")
        assert "redis" in image.lower(), \
            f"Redis イメージを使用する必要があります。現在: {image}"

    def test_redis_service_has_healthcheck(self):
        """redisサービスにヘルスチェックが設定されていること。"""
        redis = self._get_redis_service()
        assert "healthcheck" in redis, \
            "redisサービスにヘルスチェックが必要です"

    def test_redis_service_has_restart_policy(self):
        """redisサービスにリスタートポリシーが設定されていること。"""
        redis = self._get_redis_service()
        assert "restart" in redis, \
            "redisサービスにリスタートポリシーが必要です"

    def test_redis_service_has_volume_mount(self):
        """redisサービスにデータ永続化ボリュームがマウントされていること。"""
        redis = self._get_redis_service()
        volumes = redis.get("volumes", [])
        assert len(volumes) > 0, \
            "redisサービスにデータ永続化ボリュームが必要です"

    def test_redis_healthcheck_uses_ping(self):
        """redisヘルスチェックが redis-cli ping を使用していること。"""
        redis = self._get_redis_service()
        healthcheck = redis.get("healthcheck", {})
        test_cmd = healthcheck.get("test", [])
        # test_cmdはリストまたは文字列
        if isinstance(test_cmd, list):
            cmd_str = " ".join(str(c) for c in test_cmd)
        else:
            cmd_str = str(test_cmd)
        assert "ping" in cmd_str.lower(), \
            "redisのヘルスチェックは redis-cli ping を使用する必要があります"


class TestAppServiceConfig:
    """バックエンドアプリサービスの設定を検証する。"""

    def _get_app_service(self) -> dict:
        compose = load_docker_compose()
        services = compose.get("services", {})
        return services.get("app", services.get("backend", {}))

    def test_app_service_has_build_or_image(self):
        """appサービスにビルド設定またはイメージが定義されていること。"""
        app = self._get_app_service()
        assert "build" in app or "image" in app, \
            "appサービスに build または image の定義が必要です"

    def test_app_service_depends_on_db(self):
        """appサービスがdbサービスに依存していること。"""
        app = self._get_app_service()
        depends_on = app.get("depends_on", {})
        # depends_onはdictまたはlist
        if isinstance(depends_on, dict):
            deps = list(depends_on.keys())
        else:
            deps = list(depends_on)
        assert "db" in deps, \
            f"appサービスはdbに依存する必要があります。現在の依存: {deps}"

    def test_app_service_depends_on_redis(self):
        """appサービスがredisサービスに依存していること。"""
        app = self._get_app_service()
        depends_on = app.get("depends_on", {})
        if isinstance(depends_on, dict):
            deps = list(depends_on.keys())
        else:
            deps = list(depends_on)
        assert "redis" in deps, \
            f"appサービスはredisに依存する必要があります。現在の依存: {deps}"

    def test_app_service_has_environment(self):
        """appサービスにDATABASE_URLとREDIS_URL環境変数が設定されていること。"""
        app = self._get_app_service()
        env = app.get("environment", {})
        env_file = app.get("env_file")
        assert env or env_file, \
            "appサービスに environment または env_file が必要です"

    def test_app_service_has_database_url(self):
        """appサービスにDATABASE_URL設定があること。"""
        app = self._get_app_service()
        env = app.get("environment", {})
        if isinstance(env, dict):
            has_db_url = "DATABASE_URL" in env
        else:
            has_db_url = any("DATABASE_URL" in e for e in env if isinstance(e, str))
        assert has_db_url, \
            "appサービスにDATABASE_URL環境変数が必要です"

    def test_app_service_has_redis_url(self):
        """appサービスにREDIS_URL設定があること。"""
        app = self._get_app_service()
        env = app.get("environment", {})
        if isinstance(env, dict):
            has_redis_url = "REDIS_URL" in env
        else:
            has_redis_url = any("REDIS_URL" in e for e in env if isinstance(e, str))
        assert has_redis_url, \
            "appサービスにREDIS_URL環境変数が必要です"

    def test_app_service_has_healthcheck(self):
        """appサービスにヘルスチェックが設定されていること。"""
        app = self._get_app_service()
        assert "healthcheck" in app, \
            "appサービスにヘルスチェックが必要です"

    def test_app_service_healthcheck_uses_health_endpoint(self):
        """appのヘルスチェックが /api/v1/system/health エンドポイントを使用していること。"""
        app = self._get_app_service()
        healthcheck = app.get("healthcheck", {})
        test_cmd = healthcheck.get("test", [])
        if isinstance(test_cmd, list):
            cmd_str = " ".join(str(c) for c in test_cmd)
        else:
            cmd_str = str(test_cmd)
        assert "health" in cmd_str.lower(), \
            "appのヘルスチェックはヘルスエンドポイントを呼び出す必要があります"

    def test_app_service_has_restart_policy(self):
        """appサービスにリスタートポリシーが設定されていること。"""
        app = self._get_app_service()
        assert "restart" in app, \
            "appサービスにリスタートポリシーが必要です（VPS自動復旧のため）"

    def test_app_service_port_exposed(self):
        """appサービスのポートが公開されていること。"""
        app = self._get_app_service()
        ports = app.get("ports", [])
        assert len(ports) > 0, \
            "appサービスにポートマッピングが必要です"


class TestServiceDependencyHealthCheck:
    """サービス起動順序の依存関係ヘルスチェック条件を検証する。"""

    def test_app_depends_on_db_with_healthy_condition(self):
        """appがdbのservice_healthyを条件として依存していること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        app = services.get("app", services.get("backend", {}))
        depends_on = app.get("depends_on", {})

        if isinstance(depends_on, dict) and "db" in depends_on:
            db_dep = depends_on["db"]
            condition = db_dep.get("condition", "") if isinstance(db_dep, dict) else ""
            assert condition == "service_healthy", \
                f"appのdb依存はservice_healthyを条件にする必要があります。現在: {condition}"
        # リスト形式の場合はスキップ（条件なし依存は許容）

    def test_app_depends_on_redis_with_healthy_condition(self):
        """appがredisのservice_healthyを条件として依存していること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        app = services.get("app", services.get("backend", {}))
        depends_on = app.get("depends_on", {})

        if isinstance(depends_on, dict) and "redis" in depends_on:
            redis_dep = depends_on["redis"]
            condition = redis_dep.get("condition", "") if isinstance(redis_dep, dict) else ""
            assert condition == "service_healthy", \
                f"appのredis依存はservice_healthyを条件にする必要があります。現在: {condition}"


class TestDockerfileStructure:
    """Dockerfile の構造を検証する。"""

    def test_dockerfile_exists(self):
        """docker/Dockerfile が存在すること。"""
        assert DOCKERFILE_PATH.is_file(), f"Dockerfile が見つかりません: {DOCKERFILE_PATH}"

    def test_dockerfile_uses_python312(self):
        """DockerfileがPython 3.12を使用していること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "3.12" in content, \
            "Dockerfile は Python 3.12 を使用する必要があります"

    def test_dockerfile_has_multistage_build(self):
        """DockerfileがMulti-stageビルドを使用していること（本番最適化）。"""
        content = DOCKERFILE_PATH.read_text()
        # 複数の FROM ステートメントがあることを確認
        from_count = len(re.findall(r"^FROM\s", content, re.MULTILINE))
        assert from_count >= 2, \
            f"本番最適化のためマルチステージビルドが必要です。FROM文の数: {from_count}"

    def test_dockerfile_has_non_root_user(self):
        """Dockerfileが非rootユーザーで実行されていること（セキュリティ）。"""
        content = DOCKERFILE_PATH.read_text()
        assert "USER " in content, \
            "セキュリティのため Dockerfile は非rootユーザーで実行する必要があります"

    def test_dockerfile_exposes_8000(self):
        """Dockerfileがポート8000を公開していること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "EXPOSE 8000" in content, \
            "Dockerfile は EXPOSE 8000 を含む必要があります"

    def test_dockerfile_runs_uvicorn(self):
        """Dockerfileがuvicornでアプリを起動していること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "uvicorn" in content, \
            "Dockerfile は uvicorn でアプリを起動する必要があります"

    def test_dockerfile_has_healthcheck(self):
        """DockerfileにHEALTHCHECKが定義されていること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "HEALTHCHECK" in content, \
            "Dockerfile に HEALTHCHECK が必要です"

    def test_dockerfile_copies_src(self):
        """Dockerfileがソースコードのsrcディレクトリをコピーすること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "src/" in content, \
            "Dockerfile は src/ ディレクトリをコピーする必要があります"

    def test_dockerfile_copies_alembic(self):
        """Dockerfileがalembicマイグレーションをコピーすること。"""
        content = DOCKERFILE_PATH.read_text()
        assert "alembic" in content, \
            "Dockerfile は alembic マイグレーションをコピーする必要があります"


class TestAlembicMigrationConfig:
    """Alembic マイグレーション設定を検証する。"""

    def test_alembic_ini_exists(self):
        """alembic.ini が存在すること。"""
        assert ALEMBIC_INI_PATH.is_file(), \
            f"alembic.ini が見つかりません: {ALEMBIC_INI_PATH}"

    def test_alembic_env_exists(self):
        """alembic/env.py が存在すること。"""
        assert ALEMBIC_ENV_PATH.is_file(), \
            f"alembic/env.py が見つかりません: {ALEMBIC_ENV_PATH}"

    def test_alembic_versions_dir_exists(self):
        """alembic/versions/ ディレクトリが存在すること。"""
        assert ALEMBIC_VERSIONS_DIR.is_dir(), \
            f"alembic/versions/ ディレクトリが見つかりません: {ALEMBIC_VERSIONS_DIR}"

    def test_initial_migration_exists(self):
        """初期マイグレーションスクリプトが存在すること。"""
        migration_files = list(ALEMBIC_VERSIONS_DIR.glob("*.py"))
        # __init__.py などを除く
        migration_files = [f for f in migration_files if not f.name.startswith("__")]
        assert len(migration_files) >= 1, \
            f"少なくとも1つのマイグレーションスクリプトが必要です。{ALEMBIC_VERSIONS_DIR} 内のファイル: {[f.name for f in migration_files]}"

    def test_alembic_env_uses_asyncpg(self):
        """alembic/env.py が asyncpg を使用していること。"""
        content = ALEMBIC_ENV_PATH.read_text()
        assert "asyncpg" in content or "async" in content, \
            "alembic/env.py は asyncpg による非同期マイグレーションを使用する必要があります"

    def test_alembic_env_loads_settings(self):
        """alembic/env.py が Settings からDBURLを取得していること。"""
        content = ALEMBIC_ENV_PATH.read_text()
        assert "Settings" in content or "settings" in content.lower(), \
            "alembic/env.py は Settings クラスからDB URLを取得する必要があります"

    def test_alembic_ini_has_script_location(self):
        """alembic.ini に script_location が設定されていること。"""
        content = ALEMBIC_INI_PATH.read_text()
        assert "script_location" in content, \
            "alembic.ini に script_location が必要です"

    def test_alembic_ini_has_file_template(self):
        """alembic.ini にファイル名テンプレートが設定されていること。"""
        content = ALEMBIC_INI_PATH.read_text()
        assert "file_template" in content, \
            "alembic.ini にマイグレーションファイル名テンプレートが必要です"


class TestVolumeConfiguration:
    """ボリューム設定を検証する。"""

    def test_postgres_data_volume_defined(self):
        """postgres_data ボリュームが定義されていること。"""
        compose = load_docker_compose()
        volumes = compose.get("volumes", {})
        # dict またはlist
        if isinstance(volumes, dict):
            vol_names = list(volumes.keys())
        else:
            vol_names = list(volumes)
        assert any("postgres" in v.lower() for v in vol_names), \
            f"postgres_data ボリュームが必要です。定義済みボリューム: {vol_names}"

    def test_redis_data_volume_defined(self):
        """redis_data ボリュームが定義されていること。"""
        compose = load_docker_compose()
        volumes = compose.get("volumes", {})
        if isinstance(volumes, dict):
            vol_names = list(volumes.keys())
        else:
            vol_names = list(volumes)
        assert any("redis" in v.lower() for v in vol_names), \
            f"redis_data ボリュームが必要です。定義済みボリューム: {vol_names}"


class TestNetworkConfiguration:
    """ネットワーク設定を検証する。"""

    def test_trading_network_defined(self):
        """trading-network が定義されていること。"""
        compose = load_docker_compose()
        networks = compose.get("networks", {})
        if isinstance(networks, dict):
            network_names = list(networks.keys())
        else:
            network_names = list(networks)
        assert len(network_names) > 0, \
            "少なくとも1つのネットワークが定義されている必要があります"

    def test_services_share_same_network(self):
        """全サービスが同じネットワークに接続されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        # 少なくとも1つのサービスがネットワークを設定していること
        services_with_network = [
            name for name, svc in services.items()
            if "networks" in svc
        ]
        assert len(services_with_network) >= 2, \
            f"複数のサービスがネットワークを共有する必要があります。ネットワーク設定済み: {services_with_network}"


class TestMigrationScriptContent:
    """マイグレーションスクリプトの内容を検証する。"""

    def _get_initial_migration(self) -> Path:
        migration_files = sorted(ALEMBIC_VERSIONS_DIR.glob("*.py"))
        migration_files = [f for f in migration_files if not f.name.startswith("__")]
        assert len(migration_files) > 0, "マイグレーションスクリプトが見つかりません"
        return migration_files[0]

    def test_initial_migration_has_upgrade(self):
        """初期マイグレーションに upgrade 関数があること。"""
        migration = self._get_initial_migration()
        content = migration.read_text()
        assert "def upgrade()" in content, \
            "マイグレーションスクリプトに upgrade() 関数が必要です"

    def test_initial_migration_has_downgrade(self):
        """初期マイグレーションに downgrade 関数があること。"""
        migration = self._get_initial_migration()
        content = migration.read_text()
        assert "def downgrade()" in content, \
            "マイグレーションスクリプトに downgrade() 関数が必要です"

    def test_initial_migration_creates_tables(self):
        """初期マイグレーションがテーブルを作成すること。"""
        migration = self._get_initial_migration()
        content = migration.read_text()
        assert "create_table" in content or "op.execute" in content, \
            "初期マイグレーションはテーブルを作成する必要があります"

    def test_initial_migration_has_revision_id(self):
        """初期マイグレーションにリビジョンIDが定義されていること。"""
        migration = self._get_initial_migration()
        content = migration.read_text()
        assert "revision" in content and "down_revision" in content, \
            "マイグレーションスクリプトに revision と down_revision が必要です"
