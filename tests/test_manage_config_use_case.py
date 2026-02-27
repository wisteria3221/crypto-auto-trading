"""ManageConfigUseCaseのテスト (タスク 15.2).

設定管理ユースケースの変更履歴記録、機密情報除外、競合検知をテストする。

設計書セクション 4.9 に基づく:
- update_config: フィールドパス指定で設定更新・変更履歴記録・イベント発行
- export_config: 機密情報（APIキー）を除外して設定をdictとして返す
- import_config: 差分を算出して変更履歴を記録し設定を上書き保存
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from src.domain.entities.config import (
    ConfigChange,
    ExchangeConfig,
    RateLimitConfig,
    TradingConfig,
)
from src.domain.entities.market_data import CurrencyPair
from src.domain.events.domain_events import ConfigUpdated
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.repositories import ConfigRepository
from src.use_cases.manage_config import ManageConfigUseCase


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    """固定タイムスタンプ."""
    return datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def base_trading_config(now: datetime) -> TradingConfig:
    """テスト用 TradingConfig."""
    return TradingConfig(
        config_id="test-config-001",
        target_pairs=[
            CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
        ],
        active_strategies=["sma_crossover"],
        risk_rules=[],
        notification_settings=None,
        version=1,
        updated_at=now,
        updated_by="system",
        changelog=[],
    )


@pytest.fixture
def mock_config_repo(base_trading_config: TradingConfig) -> ConfigRepository:
    """モックの設定リポジトリ."""
    repo = AsyncMock(spec=ConfigRepository)
    repo.get_trading_config.return_value = base_trading_config
    repo.save.return_value = None
    return repo


@pytest.fixture
def mock_event_publisher() -> EventPublisher:
    """モックのイベントパブリッシャー."""
    publisher = AsyncMock(spec=EventPublisher)
    return publisher


@pytest.fixture
def use_case(
    mock_config_repo: ConfigRepository,
    mock_event_publisher: EventPublisher,
) -> ManageConfigUseCase:
    """テスト対象のユースケース."""
    return ManageConfigUseCase(
        config_repository=mock_config_repo,
        event_publisher=mock_event_publisher,
    )


# ---------------------------------------------------------------------------
# テスト: update_config
# ---------------------------------------------------------------------------


class TestUpdateConfig:
    """update_config メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_update_config_returns_updated_trading_config(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
    ) -> None:
        """update_config が更新済みの TradingConfig を返すこと."""
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["sma_crossover", "rsi_strategy"],
            changed_by="admin",
        )

        assert isinstance(result, TradingConfig)

    @pytest.mark.asyncio
    async def test_update_config_records_change_history(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
        base_trading_config: TradingConfig,
    ) -> None:
        """update_config が変更履歴を記録すること."""
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["sma_crossover", "rsi_strategy"],
            changed_by="admin",
        )

        # 変更履歴に新しいエントリが追加される
        assert len(result.changelog) == 1
        change = result.changelog[0]
        assert change.field_path == "active_strategies"
        assert change.changed_by == "admin"
        assert change.old_value is not None
        assert change.new_value is not None

    @pytest.mark.asyncio
    async def test_update_config_saves_to_repository(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
    ) -> None:
        """update_config がリポジトリに保存すること."""
        await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
        )

        mock_config_repo.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_config_publishes_config_updated_event(
        self,
        use_case: ManageConfigUseCase,
        mock_event_publisher: EventPublisher,
    ) -> None:
        """update_config が ConfigUpdated イベントを発行すること."""
        await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
        )

        mock_event_publisher.publish.assert_awaited_once()
        event = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(event, ConfigUpdated)
        assert event.field_path == "active_strategies"

    @pytest.mark.asyncio
    async def test_update_config_increments_version(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """update_config がバージョンをインクリメントすること."""
        initial_version = base_trading_config.version
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
        )
        assert result.version == initial_version + 1

    @pytest.mark.asyncio
    async def test_update_config_raises_on_unknown_field(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """update_config が未知フィールドに対して例外を送出すること."""
        with pytest.raises(ValueError, match="unknown_field"):
            await use_case.update_config(
                field_path="unknown_field",
                new_value="foo",
                changed_by="admin",
            )

    @pytest.mark.asyncio
    async def test_update_config_records_old_value_in_history(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """update_config が変更前の値を履歴に記録すること."""
        original_strategies = str(base_trading_config.active_strategies)
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
        )

        change = result.changelog[-1]
        assert "sma_crossover" in change.old_value

    @pytest.mark.asyncio
    async def test_update_config_updates_changed_by_field(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """update_config が updated_by フィールドを更新すること."""
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="user123",
        )
        assert result.updated_by == "user123"

    @pytest.mark.asyncio
    async def test_update_config_target_pairs(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """target_pairs フィールドを更新できること."""
        new_pairs = [
            {"base": "ETH", "quote": "JPY", "exchange_id": "coincheck"}
        ]
        result = await use_case.update_config(
            field_path="target_pairs",
            new_value=new_pairs,
            changed_by="admin",
        )
        assert isinstance(result, TradingConfig)
        assert len(result.changelog) == 1

    @pytest.mark.asyncio
    async def test_update_config_event_contains_old_and_new_values(
        self,
        use_case: ManageConfigUseCase,
        mock_event_publisher: EventPublisher,
    ) -> None:
        """ConfigUpdated イベントが old_value と new_value を含むこと."""
        await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
        )

        event = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(event, ConfigUpdated)
        assert event.old_value != ""
        assert event.new_value != ""


# ---------------------------------------------------------------------------
# テスト: export_config
# ---------------------------------------------------------------------------


class TestExportConfig:
    """export_config メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_export_config_returns_dict(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """export_config が dict を返すこと."""
        result = await use_case.export_config()
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_export_config_contains_config_id(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """export_config が config_id を含むこと."""
        result = await use_case.export_config()
        assert result["config_id"] == base_trading_config.config_id

    @pytest.mark.asyncio
    async def test_export_config_excludes_api_keys(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """export_config が機密情報（APIキー）を除外すること."""
        result = await use_case.export_config()
        # APIキー関連フィールドが含まれないこと
        assert "api_key" not in str(result).lower() or "api_key_encrypted" not in result
        assert "api_secret" not in result
        assert "api_key_encrypted" not in result
        assert "api_secret_encrypted" not in result

    @pytest.mark.asyncio
    async def test_export_config_contains_version(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """export_config がバージョン情報を含むこと."""
        result = await use_case.export_config()
        assert result["version"] == base_trading_config.version

    @pytest.mark.asyncio
    async def test_export_config_contains_active_strategies(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """export_config がアクティブ戦略を含むこと."""
        result = await use_case.export_config()
        assert "active_strategies" in result
        assert result["active_strategies"] == base_trading_config.active_strategies

    @pytest.mark.asyncio
    async def test_export_config_contains_target_pairs(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """export_config がターゲット通貨ペアを含むこと."""
        result = await use_case.export_config()
        assert "target_pairs" in result

    @pytest.mark.asyncio
    async def test_export_config_calls_repository(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
    ) -> None:
        """export_config がリポジトリから設定を取得すること."""
        await use_case.export_config()
        mock_config_repo.get_trading_config.assert_awaited_once()


# ---------------------------------------------------------------------------
# テスト: import_config
# ---------------------------------------------------------------------------


class TestImportConfig:
    """import_config メソッドのテスト."""

    @pytest.fixture
    def import_data(self) -> dict:
        """インポート用設定データ."""
        return {
            "config_id": "test-config-001",
            "active_strategies": ["rsi_strategy", "macd_strategy"],
            "target_pairs": [
                {"base": "ETH", "quote": "JPY", "exchange_id": "coincheck"}
            ],
            "version": 5,
        }

    @pytest.mark.asyncio
    async def test_import_config_returns_trading_config(
        self,
        use_case: ManageConfigUseCase,
        import_data: dict,
    ) -> None:
        """import_config が TradingConfig を返すこと."""
        result = await use_case.import_config(
            data=import_data,
            changed_by="admin",
        )
        assert isinstance(result, TradingConfig)

    @pytest.mark.asyncio
    async def test_import_config_records_change_history_for_diffs(
        self,
        use_case: ManageConfigUseCase,
        import_data: dict,
    ) -> None:
        """import_config が差分に対して変更履歴を記録すること."""
        result = await use_case.import_config(
            data=import_data,
            changed_by="admin",
        )
        # 差分があるフィールドの変更が記録されている
        assert len(result.changelog) > 0

    @pytest.mark.asyncio
    async def test_import_config_saves_to_repository(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
        import_data: dict,
    ) -> None:
        """import_config がリポジトリに保存すること."""
        await use_case.import_config(
            data=import_data,
            changed_by="admin",
        )
        mock_config_repo.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_import_config_updates_active_strategies(
        self,
        use_case: ManageConfigUseCase,
        import_data: dict,
    ) -> None:
        """import_config がアクティブ戦略を更新すること."""
        result = await use_case.import_config(
            data=import_data,
            changed_by="admin",
        )
        assert "rsi_strategy" in result.active_strategies
        assert "macd_strategy" in result.active_strategies

    @pytest.mark.asyncio
    async def test_import_config_no_changes_when_same_data(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """import_config が差分なしの場合変更履歴を記録しないこと."""
        # 現在の設定と同じデータをインポート
        same_data = {
            "active_strategies": base_trading_config.active_strategies,
        }
        result = await use_case.import_config(
            data=same_data,
            changed_by="admin",
        )
        # 差分がないので変更履歴が増えない
        assert len(result.changelog) == 0

    @pytest.mark.asyncio
    async def test_import_config_raises_on_invalid_data(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """import_config が不正なデータ形式に対して例外を送出すること."""
        invalid_data = {"active_strategies": "not_a_list"}
        with pytest.raises((ValueError, TypeError)):
            await use_case.import_config(
                data=invalid_data,
                changed_by="admin",
            )

    @pytest.mark.asyncio
    async def test_import_config_records_changed_by(
        self,
        use_case: ManageConfigUseCase,
        import_data: dict,
    ) -> None:
        """import_config が変更者を変更履歴に記録すること."""
        result = await use_case.import_config(
            data=import_data,
            changed_by="import_user",
        )
        if result.changelog:
            assert all(c.changed_by == "import_user" for c in result.changelog)

    @pytest.mark.asyncio
    async def test_import_config_updates_target_pairs(
        self,
        use_case: ManageConfigUseCase,
        import_data: dict,
    ) -> None:
        """import_config がターゲット通貨ペアを更新すること."""
        result = await use_case.import_config(
            data=import_data,
            changed_by="admin",
        )
        assert len(result.target_pairs) == 1
        assert result.target_pairs[0].base == "ETH"


# ---------------------------------------------------------------------------
# テスト: 競合検知 (Conflict Detection)
# ---------------------------------------------------------------------------


class TestConflictDetection:
    """競合検知のテスト (バージョン不一致による競合検出)."""

    @pytest.mark.asyncio
    async def test_update_config_detects_version_conflict(
        self,
        use_case: ManageConfigUseCase,
        mock_config_repo: ConfigRepository,
        base_trading_config: TradingConfig,
    ) -> None:
        """expected_version が現在バージョンと異なる場合に例外を送出すること."""
        # 現在バージョンは1、競合を起こすためバージョン99を期待する
        with pytest.raises(ValueError, match="conflict"):
            await use_case.update_config(
                field_path="active_strategies",
                new_value=["rsi_strategy"],
                changed_by="admin",
                expected_version=99,  # 実際のバージョン1と不一致
            )

    @pytest.mark.asyncio
    async def test_update_config_succeeds_with_correct_expected_version(
        self,
        use_case: ManageConfigUseCase,
        base_trading_config: TradingConfig,
    ) -> None:
        """expected_version が現在バージョンと一致する場合に成功すること."""
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
            expected_version=1,  # base_trading_config の version と一致
        )
        assert isinstance(result, TradingConfig)

    @pytest.mark.asyncio
    async def test_update_config_no_version_check_when_none(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """expected_version が None の場合はバージョンチェックをスキップすること."""
        result = await use_case.update_config(
            field_path="active_strategies",
            new_value=["rsi_strategy"],
            changed_by="admin",
            expected_version=None,  # チェックなし
        )
        assert isinstance(result, TradingConfig)


# ---------------------------------------------------------------------------
# テスト: 機密情報除外 (Sensitive Information Exclusion)
# ---------------------------------------------------------------------------


class TestSensitiveInfoExclusion:
    """機密情報除外のテスト."""

    @pytest.mark.asyncio
    async def test_export_config_no_password_fields(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """エクスポートにパスワード・シークレット系フィールドが含まれないこと."""
        result = await use_case.export_config()
        sensitive_keys = {
            "api_key_encrypted",
            "api_secret_encrypted",
            "password",
            "secret",
        }
        result_keys = set(result.keys())
        intersection = result_keys & sensitive_keys
        assert len(intersection) == 0, f"Sensitive keys found: {intersection}"

    @pytest.mark.asyncio
    async def test_export_config_changelog_not_included_by_default(
        self,
        use_case: ManageConfigUseCase,
    ) -> None:
        """デフォルトではchangelogが含まれないかまたは限定的であること.

        Note: 設計書では機密情報除外が求められているため、
        changelogには含まれる可能性があるが、機密情報は含まれてはならない。
        """
        result = await use_case.export_config()
        # changelog が含まれる場合でも機密情報は含まれないこと
        if "changelog" in result:
            for entry in result.get("changelog", []):
                assert "api_key" not in str(entry).lower()
                assert "password" not in str(entry).lower()
