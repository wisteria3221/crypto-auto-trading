"""
Fernet暗号化サービスのテスト。
TDD Phase: RED -> GREEN
タスク 6.1: FernetEncryptionService の実装テスト。

EncryptionService インターフェースを実装し、環境変数からマスターキーを取得、
MultiFernet によるキーローテーション対応を検証する。
"""
import os
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet


# ---------------------------------------------------------------------------
# テスト用ヘルパー
# ---------------------------------------------------------------------------

def generate_key() -> str:
    """テスト用に有効な Fernet キーを生成する。"""
    return Fernet.generate_key().decode("utf-8")


# ---------------------------------------------------------------------------
# モジュール・クラスの存在テスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionModuleExists:
    """モジュールとクラスが存在し、インポート可能であることを確認する。"""

    def test_module_exists(self):
        """src/frameworks/security/fernet_encryption.py が存在すること。"""
        from pathlib import Path

        path = (
            Path(__file__).parent.parent
            / "src"
            / "frameworks"
            / "security"
            / "fernet_encryption.py"
        )
        assert path.is_file(), "src/frameworks/security/fernet_encryption.py が存在しません"

    def test_class_is_importable(self):
        """FernetEncryptionService クラスがインポート可能であること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        assert FernetEncryptionService is not None

    def test_factory_function_is_importable(self):
        """create_from_settings ファクトリ関数がインポート可能であること。"""
        from src.frameworks.security.fernet_encryption import create_from_settings

        assert create_from_settings is not None


# ---------------------------------------------------------------------------
# EncryptionService インターフェース準拠テスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionServiceInterface:
    """FernetEncryptionService が EncryptionService ABC を実装していることを確認する。"""

    def test_implements_encryption_service(self):
        """FernetEncryptionService は EncryptionService のサブクラスであること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        from src.use_cases.interfaces.encryption_service import EncryptionService

        assert issubclass(FernetEncryptionService, EncryptionService)

    def test_has_encrypt_method(self):
        """encrypt メソッドが存在すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        service = FernetEncryptionService(keys=[key])
        assert hasattr(service, "encrypt")
        assert callable(service.encrypt)

    def test_has_decrypt_method(self):
        """decrypt メソッドが存在すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        service = FernetEncryptionService(keys=[key])
        assert hasattr(service, "decrypt")
        assert callable(service.decrypt)

    def test_has_rotate_key_method(self):
        """rotate_key メソッドが存在すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        service = FernetEncryptionService(keys=[key])
        assert hasattr(service, "rotate_key")
        assert callable(service.rotate_key)


# ---------------------------------------------------------------------------
# コンストラクタテスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionServiceConstructor:
    """コンストラクタの振る舞いを検証する。"""

    def test_single_key_construction(self):
        """単一キーでインスタンス化できること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        service = FernetEncryptionService(keys=[key])
        assert service is not None

    def test_multiple_keys_construction(self):
        """複数キーでインスタンス化できること（キーローテーション対応）。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key1 = generate_key()
        key2 = generate_key()
        service = FernetEncryptionService(keys=[key1, key2])
        assert service is not None

    def test_invalid_key_raises_encryption_error(self):
        """不正なキーを渡すと EncryptionError が発生すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        from src.domain.exceptions.domain_exceptions import EncryptionError

        with pytest.raises(EncryptionError):
            FernetEncryptionService(keys=["invalid-key"])

    def test_empty_keys_raises_encryption_error(self):
        """空のキーリストを渡すと EncryptionError が発生すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        from src.domain.exceptions.domain_exceptions import EncryptionError

        with pytest.raises(EncryptionError):
            FernetEncryptionService(keys=[])

    def test_partially_invalid_keys_raises_encryption_error(self):
        """キーリストに不正なキーが1つでも含まれると EncryptionError が発生すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        from src.domain.exceptions.domain_exceptions import EncryptionError

        valid_key = generate_key()
        with pytest.raises(EncryptionError):
            FernetEncryptionService(keys=[valid_key, "bad-key"])


# ---------------------------------------------------------------------------
# 暗号化テスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionEncrypt:
    """encrypt メソッドの振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        return FernetEncryptionService(keys=[key])

    @pytest.mark.asyncio
    async def test_encrypt_returns_bytes(self, service):
        """encrypt は bytes を返すこと。"""
        result = await service.encrypt("hello world")
        assert isinstance(result, bytes)

    @pytest.mark.asyncio
    async def test_encrypt_produces_different_ciphertext_each_time(self, service):
        """同じ平文でも毎回異なる暗号文が生成されること（Fernet はタイムスタンプ付き）。"""
        ct1 = await service.encrypt("same text")
        ct2 = await service.encrypt("same text")
        assert ct1 != ct2

    @pytest.mark.asyncio
    async def test_encrypt_empty_string(self, service):
        """空文字列も暗号化できること。"""
        result = await service.encrypt("")
        assert isinstance(result, bytes)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_encrypt_unicode_text(self, service):
        """Unicode 文字列（日本語等）を暗号化できること。"""
        result = await service.encrypt("暗号化テスト 日本語")
        assert isinstance(result, bytes)

    @pytest.mark.asyncio
    async def test_encrypt_long_text(self, service):
        """長い文字列も暗号化できること。"""
        long_text = "a" * 10000
        result = await service.encrypt(long_text)
        assert isinstance(result, bytes)


# ---------------------------------------------------------------------------
# 復号テスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionDecrypt:
    """decrypt メソッドの振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        return FernetEncryptionService(keys=[key])

    @pytest.mark.asyncio
    async def test_decrypt_returns_original_text(self, service):
        """暗号化した文字列を復号すると元の文字列が返ること。"""
        original = "my secret api key"
        encrypted = await service.encrypt(original)
        decrypted = await service.decrypt(encrypted)
        assert decrypted == original

    @pytest.mark.asyncio
    async def test_decrypt_empty_string_roundtrip(self, service):
        """空文字列の暗号化→復号が正しく動作すること。"""
        encrypted = await service.encrypt("")
        decrypted = await service.decrypt(encrypted)
        assert decrypted == ""

    @pytest.mark.asyncio
    async def test_decrypt_unicode_roundtrip(self, service):
        """Unicode 文字列の暗号化→復号が正しく動作すること。"""
        original = "取引所APIキー: abc123!@#$%"
        encrypted = await service.encrypt(original)
        decrypted = await service.decrypt(encrypted)
        assert decrypted == original

    @pytest.mark.asyncio
    async def test_decrypt_invalid_ciphertext_raises_encryption_error(self, service):
        """不正な暗号文を復号しようとすると EncryptionError が発生すること。"""
        from src.domain.exceptions.domain_exceptions import EncryptionError

        with pytest.raises(EncryptionError):
            await service.decrypt(b"this-is-not-valid-ciphertext")

    @pytest.mark.asyncio
    async def test_decrypt_wrong_key_raises_encryption_error(self):
        """異なるキーで暗号化されたデータを復号すると EncryptionError が発生すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        from src.domain.exceptions.domain_exceptions import EncryptionError

        key1 = generate_key()
        key2 = generate_key()
        service1 = FernetEncryptionService(keys=[key1])
        service2 = FernetEncryptionService(keys=[key2])

        encrypted = await service1.encrypt("secret")
        with pytest.raises(EncryptionError):
            await service2.decrypt(encrypted)

    @pytest.mark.asyncio
    async def test_decrypt_long_text_roundtrip(self, service):
        """長い文字列の暗号化→復号が正しく動作すること。"""
        original = "x" * 10000
        encrypted = await service.encrypt(original)
        decrypted = await service.decrypt(encrypted)
        assert decrypted == original


# ---------------------------------------------------------------------------
# MultiFernet キーローテーションテスト
# ---------------------------------------------------------------------------


class TestFernetEncryptionKeyRotation:
    """MultiFernet によるキーローテーション対応を検証する。"""

    @pytest.mark.asyncio
    async def test_decrypt_with_old_key_after_rotation(self):
        """旧キーで暗号化したデータを、新キー+旧キーの MultiFernet で復号できること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        old_key = generate_key()
        new_key = generate_key()

        # 旧キーで暗号化
        old_service = FernetEncryptionService(keys=[old_key])
        encrypted = await old_service.encrypt("api_key_12345")

        # 新キー（プライマリ）+ 旧キー で復号
        rotated_service = FernetEncryptionService(keys=[new_key, old_key])
        decrypted = await rotated_service.decrypt(encrypted)
        assert decrypted == "api_key_12345"

    @pytest.mark.asyncio
    async def test_encrypt_uses_primary_key(self):
        """暗号化は常にプライマリ（最初の）キーで行われること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key1 = generate_key()
        key2 = generate_key()

        service_with_rotation = FernetEncryptionService(keys=[key1, key2])
        encrypted = await service_with_rotation.encrypt("test data")

        # key1 だけのサービスで復号できるはず
        service_key1_only = FernetEncryptionService(keys=[key1])
        decrypted = await service_key1_only.decrypt(encrypted)
        assert decrypted == "test data"

    @pytest.mark.asyncio
    async def test_rotate_key_re_encrypts_with_primary(self):
        """rotate_key は旧キーで暗号化されたトークンを新キーで再暗号化すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        old_key = generate_key()
        new_key = generate_key()

        # 旧キーで暗号化
        old_service = FernetEncryptionService(keys=[old_key])
        old_token = await old_service.encrypt("secret_value")

        # 新キー + 旧キー のサービスでローテーション
        rotated_service = FernetEncryptionService(keys=[new_key, old_key])
        rotated_token = await rotated_service.rotate_key_token(old_token)

        # ローテーション後のトークンは新キーのみで復号できるはず
        new_service = FernetEncryptionService(keys=[new_key])
        decrypted = await new_service.decrypt(rotated_token)
        assert decrypted == "secret_value"

    @pytest.mark.asyncio
    async def test_rotate_key_method_exists_and_callable(self):
        """rotate_key メソッドが呼び出し可能であること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key = generate_key()
        service = FernetEncryptionService(keys=[key])
        # rotate_key はインターフェース上 None を返す
        result = await service.rotate_key()
        assert result is None

    @pytest.mark.asyncio
    async def test_three_key_rotation(self):
        """3つのキーでもキーローテーションが正しく動作すること。"""
        from src.frameworks.security.fernet_encryption import FernetEncryptionService

        key1 = generate_key()
        key2 = generate_key()
        key3 = generate_key()

        # key1 で暗号化
        svc1 = FernetEncryptionService(keys=[key1])
        encrypted1 = await svc1.encrypt("data_v1")

        # key2 で暗号化
        svc2 = FernetEncryptionService(keys=[key2])
        encrypted2 = await svc2.encrypt("data_v2")

        # key3（プライマリ）+ key2 + key1 で両方復号可能
        svc_all = FernetEncryptionService(keys=[key3, key2, key1])
        assert await svc_all.decrypt(encrypted1) == "data_v1"
        assert await svc_all.decrypt(encrypted2) == "data_v2"


# ---------------------------------------------------------------------------
# ファクトリ関数テスト
# ---------------------------------------------------------------------------


class TestCreateFromSettings:
    """create_from_settings ファクトリ関数を検証する。"""

    def test_create_from_settings_single_key(self):
        """Settings の encryption_key（単一キー）からサービスを生成できること。"""
        from src.frameworks.security.fernet_encryption import (
            FernetEncryptionService,
            create_from_settings,
        )

        key = generate_key()
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": key,
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            service = create_from_settings(settings)
            assert isinstance(service, FernetEncryptionService)

    def test_create_from_settings_multiple_keys_comma_separated(self):
        """カンマ区切りの複数キーからサービスを生成できること。"""
        from src.frameworks.security.fernet_encryption import (
            FernetEncryptionService,
            create_from_settings,
        )

        key1 = generate_key()
        key2 = generate_key()
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": f"{key1},{key2}",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            service = create_from_settings(settings)
            assert isinstance(service, FernetEncryptionService)

    @pytest.mark.asyncio
    async def test_create_from_settings_roundtrip(self):
        """ファクトリで生成したサービスで暗号化→復号が正しく動作すること。"""
        from src.frameworks.security.fernet_encryption import create_from_settings

        key = generate_key()
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": key,
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            service = create_from_settings(settings)
            encrypted = await service.encrypt("my_api_key")
            decrypted = await service.decrypt(encrypted)
            assert decrypted == "my_api_key"

    @pytest.mark.asyncio
    async def test_create_from_settings_key_rotation_roundtrip(self):
        """カンマ区切りキーのファクトリ生成で、旧キー暗号文も復号可能であること。"""
        from src.frameworks.security.fernet_encryption import (
            FernetEncryptionService,
            create_from_settings,
        )

        old_key = generate_key()
        new_key = generate_key()

        # 旧キーで暗号化
        old_service = FernetEncryptionService(keys=[old_key])
        encrypted = await old_service.encrypt("old_api_key")

        # ファクトリで新キー,旧キーのサービス生成
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": f"{new_key},{old_key}",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            service = create_from_settings(settings)
            decrypted = await service.decrypt(encrypted)
            assert decrypted == "old_api_key"

    def test_create_from_settings_invalid_key_raises_encryption_error(self):
        """Settings に不正なキーが設定されている場合 EncryptionError が発生すること。"""
        from src.frameworks.security.fernet_encryption import create_from_settings
        from src.domain.exceptions.domain_exceptions import EncryptionError

        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": "not-a-valid-fernet-key",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            with pytest.raises(EncryptionError):
                create_from_settings(settings)

    def test_create_from_settings_whitespace_handling(self):
        """キー文字列の前後にスペースがあっても正しく処理されること。"""
        from src.frameworks.security.fernet_encryption import (
            FernetEncryptionService,
            create_from_settings,
        )

        key = generate_key()
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": f"  {key}  ",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings

            settings = Settings()
            service = create_from_settings(settings)
            assert isinstance(service, FernetEncryptionService)
