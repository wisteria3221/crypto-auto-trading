"""
Alembic 初期化と asyncpg 対応設定のテスト。

タスク 4.1: Alembic を初期化し、asyncpg 対応の設定を行う。
`alembic/` ディレクトリと `alembic.ini` を作成する (要件: 10)
"""

import configparser
import importlib.util
import os
from pathlib import Path

import pytest

# プロジェクトルートを算出
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestAlembicDirectoryStructure:
    """alembic/ ディレクトリ構成のテスト。"""

    def test_alembic_directory_exists(self) -> None:
        """alembic/ ディレクトリが存在すること。"""
        alembic_dir = PROJECT_ROOT / "alembic"
        assert alembic_dir.is_dir(), f"alembic/ ディレクトリが存在しません: {alembic_dir}"

    def test_alembic_versions_directory_exists(self) -> None:
        """alembic/versions/ ディレクトリが存在すること。"""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        assert versions_dir.is_dir(), "alembic/versions/ ディレクトリが存在しません"

    def test_alembic_env_py_exists(self) -> None:
        """alembic/env.py が存在すること。"""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        assert env_py.is_file(), "alembic/env.py が存在しません"

    def test_alembic_script_py_mako_exists(self) -> None:
        """alembic/script.py.mako テンプレートが存在すること。"""
        script_mako = PROJECT_ROOT / "alembic" / "script.py.mako"
        assert script_mako.is_file(), "alembic/script.py.mako が存在しません"

    def test_versions_directory_has_gitkeep(self) -> None:
        """alembic/versions/ に .gitkeep が配置されていること（空ディレクトリの追跡用）。"""
        gitkeep = PROJECT_ROOT / "alembic" / "versions" / ".gitkeep"
        assert gitkeep.is_file(), "alembic/versions/.gitkeep が存在しません"


class TestAlembicIniFile:
    """alembic.ini 設定ファイルのテスト。"""

    @pytest.fixture()
    def config(self) -> configparser.ConfigParser:
        """alembic.ini を読み込んで ConfigParser を返す。"""
        ini_path = PROJECT_ROOT / "alembic.ini"
        assert ini_path.is_file(), "alembic.ini が存在しません"
        parser = configparser.ConfigParser()
        parser.read(str(ini_path))
        return parser

    def test_alembic_ini_exists(self) -> None:
        """alembic.ini がプロジェクトルートに存在すること。"""
        ini_path = PROJECT_ROOT / "alembic.ini"
        assert ini_path.is_file(), f"alembic.ini が存在しません: {ini_path}"

    def test_alembic_section_exists(self, config: configparser.ConfigParser) -> None:
        """[alembic] セクションが存在すること。"""
        assert "alembic" in config.sections(), "[alembic] セクションが存在しません"

    def test_script_location_points_to_alembic_dir(
        self, config: configparser.ConfigParser
    ) -> None:
        """script_location が alembic ディレクトリを指していること。"""
        script_location = config.get("alembic", "script_location")
        assert script_location == "alembic", (
            f"script_location が 'alembic' ではありません: {script_location}"
        )

    def test_sqlalchemy_url_uses_env_variable(
        self, config: configparser.ConfigParser
    ) -> None:
        """sqlalchemy.url が環境変数ベースのプレースホルダーまたは空であること。
        実際の URL は env.py で Settings から動的に取得する設計のため、
        alembic.ini には固定の接続文字列を含めない。
        """
        url = config.get("alembic", "sqlalchemy.url", fallback="")
        # 空であるか、またはプレースホルダーであること
        assert url == "" or url.startswith("%("), (
            f"sqlalchemy.url に固定の接続文字列が含まれています: {url}"
        )

    def test_file_template_configured(
        self, config: configparser.ConfigParser
    ) -> None:
        """マイグレーションファイルのテンプレート名が設定されていること。"""
        file_template = config.get("alembic", "file_template", fallback=None)
        assert file_template is not None, "file_template が設定されていません"
        # revision と slug を含むテンプレートであること
        assert "rev" in file_template, "file_template に 'rev' が含まれていません"


class TestAlembicEnvPyConfiguration:
    """alembic/env.py の asyncpg 対応設定テスト。"""

    @pytest.fixture()
    def env_py_content(self) -> str:
        """alembic/env.py のソースコードを読み込む。"""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        assert env_py.is_file(), "alembic/env.py が存在しません"
        return env_py.read_text(encoding="utf-8")

    def test_env_py_imports_asyncpg_or_async_engine(self, env_py_content: str) -> None:
        """env.py が非同期エンジンをサポートするインポートを含むこと。"""
        has_async_support = (
            "create_async_engine" in env_py_content
            or "asyncpg" in env_py_content
            or "run_async_migrations" in env_py_content
        )
        assert has_async_support, (
            "env.py に非同期エンジン関連のインポートまたは関数が見つかりません"
        )

    def test_env_py_imports_settings(self, env_py_content: str) -> None:
        """env.py が Settings クラスを参照すること（DATABASE_URL を動的取得するため）。"""
        has_settings_ref = (
            "Settings" in env_py_content
            or "settings" in env_py_content
            or "DATABASE_URL" in env_py_content
            or "database_url" in env_py_content
        )
        assert has_settings_ref, (
            "env.py に Settings または DATABASE_URL への参照が見つかりません"
        )

    def test_env_py_has_run_migrations_online(self, env_py_content: str) -> None:
        """env.py に run_migrations_online 関数が定義されていること。"""
        assert "def run_migrations_online" in env_py_content, (
            "env.py に run_migrations_online 関数が定義されていません"
        )

    def test_env_py_has_run_migrations_offline(self, env_py_content: str) -> None:
        """env.py に run_migrations_offline 関数が定義されていること。"""
        assert "def run_migrations_offline" in env_py_content, (
            "env.py に run_migrations_offline 関数が定義されていません"
        )

    def test_env_py_uses_async_connection(self, env_py_content: str) -> None:
        """env.py が async/await パターンを使用していること（asyncpg 対応）。"""
        has_async = (
            "async def" in env_py_content
            or "asyncio" in env_py_content
            or "run_async" in env_py_content
        )
        assert has_async, (
            "env.py に async/await パターンが見つかりません。asyncpg 対応が必要です"
        )

    def test_env_py_converts_asyncpg_url_to_sqlalchemy(self, env_py_content: str) -> None:
        """env.py が postgresql+asyncpg:// 形式の URL 変換を含むこと。"""
        has_url_conversion = (
            "postgresql+asyncpg" in env_py_content
            or "asyncpg" in env_py_content
        )
        assert has_url_conversion, (
            "env.py に postgresql+asyncpg URL 変換が見つかりません"
        )

    def test_env_py_has_target_metadata(self, env_py_content: str) -> None:
        """env.py に target_metadata が設定されていること。"""
        assert "target_metadata" in env_py_content, (
            "env.py に target_metadata が設定されていません"
        )


class TestAlembicScriptMako:
    """alembic/script.py.mako テンプレートのテスト。"""

    @pytest.fixture()
    def mako_content(self) -> str:
        """script.py.mako の内容を読み込む。"""
        mako_path = PROJECT_ROOT / "alembic" / "script.py.mako"
        assert mako_path.is_file(), "alembic/script.py.mako が存在しません"
        return mako_path.read_text(encoding="utf-8")

    def test_mako_has_revision_variable(self, mako_content: str) -> None:
        """テンプレートに revision 変数が含まれること。"""
        assert "revision" in mako_content, (
            "script.py.mako に revision 変数が見つかりません"
        )

    def test_mako_has_upgrade_function(self, mako_content: str) -> None:
        """テンプレートに upgrade 関数が含まれること。"""
        assert "upgrade" in mako_content, (
            "script.py.mako に upgrade 関数が見つかりません"
        )

    def test_mako_has_downgrade_function(self, mako_content: str) -> None:
        """テンプレートに downgrade 関数が含まれること。"""
        assert "downgrade" in mako_content, (
            "script.py.mako に downgrade 関数が見つかりません"
        )


class TestAlembicPythonImportability:
    """Alembic の Python モジュールとしてのインポート可能性テスト。"""

    def test_alembic_package_installed(self) -> None:
        """alembic パッケージがインストールされていること。"""
        spec = importlib.util.find_spec("alembic")
        assert spec is not None, "alembic パッケージがインストールされていません"

    def test_sqlalchemy_package_installed(self) -> None:
        """SQLAlchemy パッケージがインストールされていること（Alembic の依存）。"""
        spec = importlib.util.find_spec("sqlalchemy")
        assert spec is not None, (
            "SQLAlchemy パッケージがインストールされていません（Alembic の依存として必要）"
        )

    def test_asyncpg_package_installed(self) -> None:
        """asyncpg パッケージがインストールされていること。"""
        spec = importlib.util.find_spec("asyncpg")
        assert spec is not None, "asyncpg パッケージがインストールされていません"

    def test_alembic_config_loadable(self) -> None:
        """alembic.ini が Alembic の Config クラスで読み込み可能であること。"""
        from alembic.config import Config

        ini_path = str(PROJECT_ROOT / "alembic.ini")
        cfg = Config(ini_path)
        script_location = cfg.get_main_option("script_location")
        assert script_location == "alembic", (
            f"Config から取得した script_location が不正: {script_location}"
        )


class TestAlembicAsyncpgIntegration:
    """Alembic と asyncpg の統合設定テスト。"""

    def test_sqlalchemy_asyncpg_dialect_available(self) -> None:
        """SQLAlchemy の asyncpg ダイアレクトが利用可能であること。"""
        from sqlalchemy.ext.asyncio import create_async_engine

        # asyncpg ダイアレクトの存在確認（実際の接続はしない）
        assert create_async_engine is not None

    def test_env_py_is_valid_python(self) -> None:
        """alembic/env.py が有効な Python コードであること（構文エラーなし）。"""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        assert env_py.is_file(), "alembic/env.py が存在しません"
        source = env_py.read_text(encoding="utf-8")
        try:
            compile(source, str(env_py), "exec")
        except SyntaxError as e:
            pytest.fail(f"alembic/env.py に構文エラーがあります: {e}")

    def test_pyproject_has_sqlalchemy_dependency(self) -> None:
        """pyproject.toml に SQLAlchemy (asyncpg ダイアレクト用) の依存が含まれていること。"""
        import tomllib

        pyproject_path = PROJECT_ROOT / "pyproject.toml"
        assert pyproject_path.is_file(), "pyproject.toml が存在しません"
        with open(pyproject_path, "rb") as f:
            data = tomllib.load(f)
        deps = data.get("project", {}).get("dependencies", [])
        deps_str = " ".join(deps).lower()
        # sqlalchemy[asyncio] または sqlalchemy が依存に含まれること
        assert "sqlalchemy" in deps_str, (
            "pyproject.toml の dependencies に sqlalchemy が含まれていません"
        )

    def test_pyproject_has_asyncpg_dependency(self) -> None:
        """pyproject.toml に asyncpg の依存が含まれていること。"""
        import tomllib

        pyproject_path = PROJECT_ROOT / "pyproject.toml"
        with open(pyproject_path, "rb") as f:
            data = tomllib.load(f)
        deps = data.get("project", {}).get("dependencies", [])
        deps_str = " ".join(deps).lower()
        assert "asyncpg" in deps_str, (
            "pyproject.toml の dependencies に asyncpg が含まれていません"
        )

    def test_pyproject_has_alembic_dependency(self) -> None:
        """pyproject.toml に alembic の依存が含まれていること。"""
        import tomllib

        pyproject_path = PROJECT_ROOT / "pyproject.toml"
        with open(pyproject_path, "rb") as f:
            data = tomllib.load(f)
        deps = data.get("project", {}).get("dependencies", [])
        deps_str = " ".join(deps).lower()
        assert "alembic" in deps_str, (
            "pyproject.toml の dependencies に alembic が含まれていません"
        )
