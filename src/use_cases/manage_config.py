"""
設定管理 Use Case (ManageConfigUseCase)。

設計書セクション 4.9 に基づき、取引パラメータ・取引所設定・戦略設定の
一元管理を行うユースケースを実装する。

依存インターフェース:
- ConfigRepository: 設定永続化
- EventPublisher: イベント発行

要件トレーサビリティ: 10（設定管理）
"""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Optional

from src.domain.entities.config import ConfigChange, TradingConfig
from src.domain.entities.market_data import CurrencyPair
from src.domain.events.domain_events import ConfigUpdated
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.repositories import ConfigRepository

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 更新可能なフィールドの定義
# ---------------------------------------------------------------------------
_UPDATABLE_FIELDS: frozenset[str] = frozenset(
    {
        "target_pairs",
        "active_strategies",
        "updated_by",
    }
)


class ManageConfigUseCase:
    """
    設定管理 Use Case。

    取引パラメータ・取引所設定・戦略設定の一元管理を提供する。
    変更履歴の記録、設定のエクスポート・インポート機能を実装する。

    Args:
        config_repository: 設定永続化リポジトリ。
        event_publisher: ドメインイベントのパブリッシャー。
    """

    def __init__(
        self,
        config_repository: ConfigRepository,
        event_publisher: EventPublisher,
    ) -> None:
        self._config_repo = config_repository
        self._event_publisher = event_publisher

    # ------------------------------------------------------------------
    # update_config
    # ------------------------------------------------------------------
    async def update_config(
        self,
        field_path: str,
        new_value: Any,
        changed_by: str,
        expected_version: Optional[int] = None,
    ) -> TradingConfig:
        """設定フィールドを更新し、変更履歴を記録し、イベントを発行する。

        Args:
            field_path: 更新するフィールドのパス（例: "active_strategies"）。
            new_value: 新しい値。
            changed_by: 変更者の識別子（ユーザー名等）。
            expected_version: 楽観的ロックのためのバージョン期待値。
                None の場合はバージョンチェックをスキップ。

        Returns:
            更新後の TradingConfig。

        Raises:
            ValueError: フィールドが不明な場合、またはバージョン競合が発生した場合。
        """
        if field_path not in _UPDATABLE_FIELDS:
            raise ValueError(
                f"Unknown or non-updatable field: {field_path}. "
                f"Updatable fields: {sorted(_UPDATABLE_FIELDS)}"
            )

        # 現在の設定を取得
        config = await self._config_repo.get_trading_config()

        # バージョン競合チェック
        if expected_version is not None and config.version != expected_version:
            raise ValueError(
                f"Version conflict: expected {expected_version}, "
                f"current is {config.version}. Please reload and retry."
            )

        # 変更前の値を取得
        old_value = self._get_field_value(config, field_path)
        old_value_str = self._serialize_value(old_value)
        new_value_str = self._serialize_value(new_value)

        # 変更履歴を作成
        change = ConfigChange(
            changed_at=datetime.now(timezone.utc),
            field_path=field_path,
            old_value=old_value_str,
            new_value=new_value_str,
            changed_by=changed_by,
        )

        # 設定を更新
        updated_config = self._apply_update(config, field_path, new_value)
        updated_config = self._append_changelog(updated_config, change)
        updated_config = self._increment_version(updated_config, changed_by)

        # リポジトリに保存
        await self._config_repo.save(updated_config)

        # ConfigUpdated イベントを発行
        event = ConfigUpdated(
            field_path=field_path,
            old_value=old_value_str,
            new_value=new_value_str,
        )
        await self._event_publisher.publish(event)

        logger.info(
            "Config updated",
            field_path=field_path,
            changed_by=changed_by,
            version=updated_config.version,
        )
        return updated_config

    # ------------------------------------------------------------------
    # export_config
    # ------------------------------------------------------------------
    async def export_config(self) -> dict:
        """現在の設定を機密情報を除外した辞書形式でエクスポートする。

        APIキー等の機密情報は含まれない。

        Returns:
            設定内容を表す辞書。機密情報は除外済み。
        """
        config = await self._config_repo.get_trading_config()

        target_pairs_serialized = [
            {
                "base": pair.base,
                "quote": pair.quote,
                "exchange_id": pair.exchange_id,
            }
            for pair in config.target_pairs
        ]

        return {
            "config_id": config.config_id,
            "target_pairs": target_pairs_serialized,
            "active_strategies": config.active_strategies,
            "version": config.version,
            "updated_at": config.updated_at.isoformat(),
            "updated_by": config.updated_by,
            # 機密情報（api_key_encrypted, api_secret_encrypted 等）は含めない
        }

    # ------------------------------------------------------------------
    # import_config
    # ------------------------------------------------------------------
    async def import_config(self, data: dict, changed_by: str) -> TradingConfig:
        """外部データから設定をインポートし、差分を変更履歴として記録する。

        Args:
            data: インポートする設定データ（辞書形式）。
            changed_by: 変更者の識別子。

        Returns:
            インポート後の TradingConfig。

        Raises:
            ValueError: データ形式が不正な場合。
            TypeError: データ型が不正な場合。
        """
        # バリデーション
        self._validate_import_data(data)

        # 現在の設定を取得
        config = await self._config_repo.get_trading_config()

        now = datetime.now(timezone.utc)
        changelog: list[ConfigChange] = []

        # active_strategies の差分を検出
        if "active_strategies" in data:
            new_strategies = data["active_strategies"]
            if new_strategies != config.active_strategies:
                changelog.append(
                    ConfigChange(
                        changed_at=now,
                        field_path="active_strategies",
                        old_value=self._serialize_value(config.active_strategies),
                        new_value=self._serialize_value(new_strategies),
                        changed_by=changed_by,
                    )
                )
                config = self._apply_update(config, "active_strategies", new_strategies)

        # target_pairs の差分を検出
        if "target_pairs" in data:
            new_pairs_data = data["target_pairs"]
            new_pairs = self._parse_target_pairs(new_pairs_data)
            old_pairs_str = self._serialize_value(
                [{"base": p.base, "quote": p.quote, "exchange_id": p.exchange_id}
                 for p in config.target_pairs]
            )
            new_pairs_str = self._serialize_value(new_pairs_data)
            if old_pairs_str != new_pairs_str:
                changelog.append(
                    ConfigChange(
                        changed_at=now,
                        field_path="target_pairs",
                        old_value=old_pairs_str,
                        new_value=new_pairs_str,
                        changed_by=changed_by,
                    )
                )
                config = self._apply_update(config, "target_pairs", new_pairs_data)

        # 変更がある場合のみ保存
        if changelog:
            # changelog を追記
            config = replace(
                config,
                changelog=config.changelog + changelog,
                version=config.version + 1,
                updated_at=now,
                updated_by=changed_by,
            )
            await self._config_repo.save(config)
        else:
            # 変更なし: changelogは空のまま返す
            config = replace(config, changelog=[])

        return config

    # ------------------------------------------------------------------
    # プライベートヘルパー
    # ------------------------------------------------------------------
    def _get_field_value(self, config: TradingConfig, field_path: str) -> Any:
        """フィールドパスから設定値を取得する。"""
        return getattr(config, field_path)

    def _serialize_value(self, value: Any) -> str:
        """値を文字列に変換する。"""
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            return str(value)

    def _apply_update(
        self, config: TradingConfig, field_path: str, new_value: Any
    ) -> TradingConfig:
        """TradingConfig の指定フィールドを新しい値で更新する。

        Args:
            config: 更新前の設定。
            field_path: 更新するフィールド名。
            new_value: 新しい値。

        Returns:
            更新後の TradingConfig（新しいオブジェクト）。
        """
        if field_path == "target_pairs":
            parsed_pairs = self._parse_target_pairs(new_value)
            return replace(config, target_pairs=parsed_pairs)
        elif field_path == "active_strategies":
            return replace(config, active_strategies=new_value)
        elif field_path == "updated_by":
            return replace(config, updated_by=new_value)
        else:
            raise ValueError(f"Cannot apply update for field: {field_path}")

    def _parse_target_pairs(self, pairs_data: list) -> list[CurrencyPair]:
        """辞書リストから CurrencyPair オブジェクトリストに変換する。"""
        result = []
        for item in pairs_data:
            if isinstance(item, CurrencyPair):
                result.append(item)
            elif isinstance(item, dict):
                result.append(
                    CurrencyPair(
                        base=item.get("base", ""),
                        quote=item.get("quote", ""),
                        exchange_id=item.get("exchange_id", ""),
                    )
                )
            else:
                raise ValueError(f"Invalid pair format: {item}")
        return result

    def _append_changelog(
        self, config: TradingConfig, change: ConfigChange
    ) -> TradingConfig:
        """変更履歴を追記した新しい TradingConfig を返す。"""
        return replace(config, changelog=config.changelog + [change])

    def _increment_version(self, config: TradingConfig, changed_by: str) -> TradingConfig:
        """バージョンをインクリメントした新しい TradingConfig を返す。"""
        return replace(
            config,
            version=config.version + 1,
            updated_at=datetime.now(timezone.utc),
            updated_by=changed_by,
        )

    def _validate_import_data(self, data: dict) -> None:
        """インポートデータを検証する。

        Raises:
            ValueError: データ形式が不正な場合。
            TypeError: データ型が不正な場合。
        """
        if "active_strategies" in data:
            value = data["active_strategies"]
            if not isinstance(value, list):
                raise ValueError(
                    f"'active_strategies' must be a list, got {type(value).__name__}"
                )

        if "target_pairs" in data:
            value = data["target_pairs"]
            if not isinstance(value, list):
                raise ValueError(
                    f"'target_pairs' must be a list, got {type(value).__name__}"
                )
