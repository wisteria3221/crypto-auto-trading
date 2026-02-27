"""
タスク 28.2: Phase 3統合テスト - 全コンテナのDocker Compose連携動作確認

フロントエンドコンテナを含む全4サービス（db, redis, app, frontend）の
Docker Compose設定を構造的に検証する。
実際のコンテナ起動は行わず、設定の妥当性を確認する。

要件: 11 (Web管理ダッシュボード), 10 (デプロイ設定)
"""
from pathlib import Path

import pytest
import yaml


PROJECT_ROOT = Path(__file__).parent.parent
DOCKER_DIR = PROJECT_ROOT / "docker"
DOCKER_COMPOSE_PATH = DOCKER_DIR / "docker-compose.yml"
DOCKERFILE_FRONTEND_PATH = DOCKER_DIR / "Dockerfile.frontend"


def load_docker_compose() -> dict:
    """docker-compose.yml を読み込んでパースする。"""
    with DOCKER_COMPOSE_PATH.open() as f:
        return yaml.safe_load(f)


# ===========================================================================
# フロントエンドサービスの設定検証
# ===========================================================================


class TestFrontendServiceExists:
    """フロントエンドサービスがDocker Composeに定義されていることを検証する。"""

    def test_frontend_service_defined(self):
        """frontend サービスが docker-compose.yml に定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        frontend_services = [
            name for name in services
            if "frontend" in name.lower() or "next" in name.lower()
        ]
        assert len(frontend_services) > 0, (
            f"フロントエンドサービスが見つかりません。"
            f"定義済みサービス: {list(services.keys())}"
        )

    def test_all_four_services_defined(self):
        """db, redis, app, frontend の4サービスが定義されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        assert len(services) >= 4, (
            f"全4サービス（db, redis, app, frontend）が必要です。"
            f"現在: {len(services)} ({list(services.keys())})"
        )

    def test_dockerfile_frontend_exists(self):
        """docker/Dockerfile.frontend が存在すること。"""
        assert DOCKERFILE_FRONTEND_PATH.is_file(), (
            f"Dockerfile.frontend が見つかりません: {DOCKERFILE_FRONTEND_PATH}"
        )


class TestFrontendServiceConfig:
    """フロントエンドサービスの設定詳細を検証する。"""

    def _get_frontend_service(self) -> dict:
        compose = load_docker_compose()
        services = compose.get("services", {})
        return services.get("frontend", services.get("next", {}))

    def test_frontend_has_build_or_image(self):
        """frontendサービスにビルド設定またはイメージが定義されていること。"""
        frontend = self._get_frontend_service()
        assert "build" in frontend or "image" in frontend, (
            "frontendサービスに build または image の定義が必要です"
        )

    def test_frontend_depends_on_app(self):
        """frontendサービスがappサービスに依存していること。"""
        frontend = self._get_frontend_service()
        depends_on = frontend.get("depends_on", {})
        if isinstance(depends_on, dict):
            deps = list(depends_on.keys())
        else:
            deps = list(depends_on)
        assert "app" in deps, (
            f"frontendサービスはappに依存する必要があります。現在の依存: {deps}"
        )

    def test_frontend_port_exposed(self):
        """frontendサービスのポートが公開されていること（デフォルト3000）。"""
        frontend = self._get_frontend_service()
        ports = frontend.get("ports", [])
        assert len(ports) > 0, (
            "frontendサービスにポートマッピングが必要です（例: 3000:3000）"
        )

    def test_frontend_has_restart_policy(self):
        """frontendサービスにリスタートポリシーが設定されていること。"""
        frontend = self._get_frontend_service()
        assert "restart" in frontend, (
            "frontendサービスにリスタートポリシーが必要です（VPS自動復旧のため）"
        )

    def test_frontend_has_environment(self):
        """frontendサービスに環境変数設定があること。"""
        frontend = self._get_frontend_service()
        has_env = "environment" in frontend or "env_file" in frontend
        assert has_env, (
            "frontendサービスに environment または env_file が必要です"
        )

    def test_frontend_has_api_url_env(self):
        """frontendサービスにNEXT_PUBLIC_API_URL設定があること。"""
        frontend = self._get_frontend_service()
        env = frontend.get("environment", {})
        if isinstance(env, dict):
            has_api_url = "NEXT_PUBLIC_API_URL" in env
        else:
            has_api_url = any("NEXT_PUBLIC_API_URL" in str(e) for e in env)
        assert has_api_url, (
            "frontendサービスにNEXT_PUBLIC_API_URL環境変数が必要です"
        )

    def test_frontend_has_ws_url_env(self):
        """frontendサービスにNEXT_PUBLIC_WS_URL設定があること。"""
        frontend = self._get_frontend_service()
        env = frontend.get("environment", {})
        if isinstance(env, dict):
            has_ws_url = "NEXT_PUBLIC_WS_URL" in env
        else:
            has_ws_url = any("NEXT_PUBLIC_WS_URL" in str(e) for e in env)
        assert has_ws_url, (
            "frontendサービスにNEXT_PUBLIC_WS_URL環境変数が必要です"
        )

    def test_frontend_has_healthcheck(self):
        """frontendサービスにヘルスチェックが設定されていること。"""
        frontend = self._get_frontend_service()
        assert "healthcheck" in frontend, (
            "frontendサービスにヘルスチェックが必要です"
        )

    def test_frontend_shares_trading_network(self):
        """frontendサービスがバックエンドと同じネットワークに接続されていること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        frontend = services.get("frontend", {})
        app = services.get("app", {})

        frontend_networks = set(frontend.get("networks", {}).keys()
                                if isinstance(frontend.get("networks"), dict)
                                else frontend.get("networks", []))
        app_networks = set(app.get("networks", {}).keys()
                           if isinstance(app.get("networks"), dict)
                           else app.get("networks", []))

        shared = frontend_networks & app_networks
        assert len(shared) > 0 or (not frontend_networks and not app_networks), (
            f"frontendとappは同じネットワークを共有する必要があります。"
            f"frontend: {frontend_networks}, app: {app_networks}"
        )


# ===========================================================================
# フロントエンド依存関係のヘルスチェック条件
# ===========================================================================


class TestFrontendDependencyConditions:
    """frontendサービスの起動依存条件を検証する。"""

    def test_frontend_depends_on_app_with_healthy_condition(self):
        """frontendがappのservice_healthyを条件として依存していること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        frontend = services.get("frontend", {})
        depends_on = frontend.get("depends_on", {})

        if isinstance(depends_on, dict) and "app" in depends_on:
            app_dep = depends_on["app"]
            condition = (
                app_dep.get("condition", "")
                if isinstance(app_dep, dict)
                else ""
            )
            assert condition == "service_healthy", (
                f"frontendのapp依存はservice_healthyを条件にする必要があります。"
                f"現在: {condition}"
            )


# ===========================================================================
# Dockerfile.frontend の構造検証
# ===========================================================================


class TestDockerfileFrontendStructure:
    """docker/Dockerfile.frontend の構造を検証する。"""

    def test_dockerfile_frontend_uses_node(self):
        """Dockerfile.frontendがNode.jsイメージを使用していること。"""
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        assert "node" in content.lower(), (
            "Dockerfile.frontend は Node.js イメージを使用する必要があります"
        )

    def test_dockerfile_frontend_has_multistage_build(self):
        """Dockerfile.frontendがマルチステージビルドを使用していること。"""
        import re
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        from_count = len(re.findall(r"^FROM\s", content, re.MULTILINE))
        assert from_count >= 2, (
            f"Dockerfile.frontend は本番最適化のためマルチステージビルドが必要です。"
            f"FROM文の数: {from_count}"
        )

    def test_dockerfile_frontend_exposes_3000(self):
        """Dockerfile.frontendがポート3000を公開していること。"""
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        assert "EXPOSE 3000" in content, (
            "Dockerfile.frontend は EXPOSE 3000 を含む必要があります"
        )

    def test_dockerfile_frontend_has_non_root_user(self):
        """Dockerfile.frontendが非rootユーザーで実行されていること。"""
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        assert "USER " in content, (
            "セキュリティのため Dockerfile.frontend は非rootユーザーで実行する必要があります"
        )

    def test_dockerfile_frontend_builds_nextjs(self):
        """Dockerfile.frontendがNext.jsのビルドコマンドを含むこと。"""
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        assert "npm run build" in content or "next build" in content, (
            "Dockerfile.frontend は Next.js のビルドを実行する必要があります"
        )

    def test_dockerfile_frontend_copies_frontend_source(self):
        """Dockerfile.frontendがフロントエンドソースをコピーすること。"""
        content = DOCKERFILE_FRONTEND_PATH.read_text()
        assert "frontend" in content, (
            "Dockerfile.frontend は frontend ソースコードをコピーする必要があります"
        )


# ===========================================================================
# サービス間通信の設定検証
# ===========================================================================


class TestServiceCommunication:
    """全サービス間の通信設定を検証する。"""

    def test_frontend_api_url_points_to_app_service(self):
        """frontendのAPI URLがappサービスを参照していること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        frontend = services.get("frontend", {})
        env = frontend.get("environment", {})

        if isinstance(env, dict):
            api_url = env.get("NEXT_PUBLIC_API_URL", "")
        else:
            api_url_entries = [e for e in env if "NEXT_PUBLIC_API_URL" in str(e)]
            api_url = api_url_entries[0] if api_url_entries else ""

        # appサービス名またはlocalhostを参照していること
        assert "app" in str(api_url) or "localhost" in str(api_url), (
            f"NEXT_PUBLIC_API_URL はappサービスを参照する必要があります。現在: {api_url}"
        )

    def test_app_api_url_uses_internal_hostname(self):
        """appのDATABASE_URLがDockerネットワーク内のホスト名を使用していること。"""
        compose = load_docker_compose()
        services = compose.get("services", {})
        app = services.get("app", {})
        env = app.get("environment", {})

        if isinstance(env, dict):
            db_url = env.get("DATABASE_URL", "")
        else:
            db_url_entries = [e for e in env if "DATABASE_URL" in str(e)]
            db_url = db_url_entries[0] if db_url_entries else ""

        # Docker Compose内ではサービス名（db）を使用すること
        assert "db" in str(db_url) or "@db" in str(db_url), (
            f"DATABASE_URL はDockerネットワーク内のホスト名(db)を使用する必要があります。"
            f"現在: {db_url}"
        )

    def test_all_services_in_same_network(self):
        """全サービスが共通ネットワークを通じて通信できること。"""
        compose = load_docker_compose()
        networks = compose.get("networks", {})
        assert len(networks) >= 1, (
            "全サービスが通信するためのネットワークが少なくとも1つ必要です"
        )

        services = compose.get("services", {})
        # いずれかのサービスがネットワークを使用していること
        services_with_network = [
            name for name, svc in services.items()
            if "networks" in svc
        ]
        assert len(services_with_network) >= 3, (
            f"主要サービスがネットワークを共有する必要があります。"
            f"ネットワーク設定済み: {services_with_network}"
        )
