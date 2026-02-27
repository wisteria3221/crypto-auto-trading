"""
Fernet 暗号化サービス実装。

EncryptionService インターフェースを実装し、cryptography ライブラリの
Fernet / MultiFernet を使用した対称暗号化と鍵ローテーションを提供する。

APIキー等の機密データの暗号化・復号・鍵ローテーションに使用する。
"""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from src.domain.exceptions.domain_exceptions import EncryptionError
from src.use_cases.interfaces.encryption_service import EncryptionService


class FernetEncryptionService(EncryptionService):
    """
    Fernet 対称暗号化によるEncryptionService 実装。

    MultiFernet を使用し、複数キーによるキーローテーションに対応する。
    キーリストの最初のキーがプライマリキー（暗号化に使用）となり、
    復号時は全キーを順番に試行する。

    Args:
        keys: Fernet キー文字列のリスト。最初の要素がプライマリキー。
              各キーは base64url エンコードされた 32 バイトの鍵である必要がある。

    Raises:
        EncryptionError: キーリストが空の場合、または不正なキーが含まれる場合。
    """

    def __init__(self, keys: list[str]) -> None:
        if not keys:
            raise EncryptionError("暗号化キーが指定されていません。少なくとも1つのキーが必要です。")

        fernet_instances: list[Fernet] = []
        for i, key in enumerate(keys):
            try:
                fernet_instances.append(Fernet(key.encode("utf-8")))
            except (ValueError, Exception) as e:
                raise EncryptionError(
                    f"暗号化キー（インデックス {i}）が不正です: {e}"
                ) from e

        self._multi_fernet = MultiFernet(fernet_instances)

    async def encrypt(self, plaintext: str) -> bytes:
        """
        平文を暗号化する。

        プライマリ（最初の）Fernet キーを使用して暗号化を行う。
        Fernet はタイムスタンプ付きトークンを生成するため、
        同じ平文でも毎回異なる暗号文が生成される。

        Args:
            plaintext: 暗号化する平文文字列。

        Returns:
            暗号化されたバイト列（Fernet トークン）。

        Raises:
            EncryptionError: 暗号化に失敗した場合。
        """
        try:
            return self._multi_fernet.encrypt(plaintext.encode("utf-8"))
        except Exception as e:
            raise EncryptionError(f"暗号化に失敗しました: {e}") from e

    async def decrypt(self, ciphertext: bytes) -> str:
        """
        暗号文を復号する。

        MultiFernet を使用し、登録された全キーを順番に試行して復号する。
        これによりキーローテーション中も旧キーで暗号化されたデータを復号できる。

        Args:
            ciphertext: 復号するバイト列（Fernet トークン）。

        Returns:
            復号された平文文字列。

        Raises:
            EncryptionError: 復号に失敗した場合（不正なトークン、該当キーなし等）。
        """
        try:
            return self._multi_fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, Exception) as e:
            raise EncryptionError(f"復号に失敗しました: {e}") from e

    async def rotate_key(self) -> None:
        """
        キーローテーション操作（インターフェース準拠用）。

        個別トークンのローテーションは rotate_key_token メソッドを使用する。
        このメソッドはインターフェース準拠のため提供され、
        バッチローテーション等の上位層での利用を想定する。
        """
        pass

    async def rotate_key_token(self, token: bytes) -> bytes:
        """
        既存のトークンを現在のプライマリキーで再暗号化する。

        MultiFernet.rotate() を使用し、旧キーで暗号化されたトークンを
        現在のプライマリキーで再暗号化する。

        Args:
            token: ローテーション対象の Fernet トークン。

        Returns:
            プライマリキーで再暗号化されたトークン。

        Raises:
            EncryptionError: ローテーションに失敗した場合。
        """
        try:
            return self._multi_fernet.rotate(token)
        except (InvalidToken, Exception) as e:
            raise EncryptionError(f"キーローテーションに失敗しました: {e}") from e


def create_from_settings(settings: object) -> FernetEncryptionService:
    """
    Settings オブジェクトから FernetEncryptionService を生成するファクトリ関数。

    Settings.encryption_key からキー文字列を読み取り、
    カンマ区切りの場合は複数キーとしてパースする。
    最初のキーがプライマリキー、以降が旧キー（ローテーション用）となる。

    Args:
        settings: encryption_key 属性を持つ設定オブジェクト。

    Returns:
        設定に基づいて初期化された FernetEncryptionService インスタンス。

    Raises:
        EncryptionError: キーが不正な場合。
    """
    raw_key: str = getattr(settings, "encryption_key", "")
    if not raw_key or not raw_key.strip():
        raise EncryptionError("ENCRYPTION_KEY が設定されていません。")

    keys = [k.strip() for k in raw_key.split(",") if k.strip()]
    if not keys:
        raise EncryptionError("ENCRYPTION_KEY のパース結果が空です。")

    return FernetEncryptionService(keys=keys)
