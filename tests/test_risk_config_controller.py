"""
タスク 18.6: リスク管理APIと設定管理APIエンドポイントのテスト。

GET  /api/v1/risk/rules
PUT  /api/v1/risk/rules/{id}
GET  /api/v1/risk/status
GET  /api/v1/config
PUT  /api/v1/config
POST /api/v1/config/export
POST /api/v1/config/import
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def sample_risk_rule():
    """サンプルリスクルールエンティティ。"""
    from src.domain.entities.risk import RiskRule
    from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

    return RiskRule(
        rule_id="rule-001",
        rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
        scope=RiskScope.GLOBAL,
        currency_pair=None,
        exchange_id=None,
        threshold=Decimal("100000"),
        is_active=True,
    )


@pytest.fixture
def sample_trading_config():
    """サンプル取引設定エンティティ。"""
    from src.domain.entities.config import TradingConfig
    from src.domain.entities.market_data import CurrencyPair

    pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    return TradingConfig(
        config_id="cfg-001",
        target_pairs=[pair],
        active_strategies=["sma-001"],
        risk_rules=[],
        notification_settings=None,
        version=1,
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_by="admin",
        changelog=[],
    )


@pytest.fixture
def mock_risk_rule_repository(sample_risk_rule):
    """モックリスクルールリポジトリ。"""
    repo = AsyncMock()
    repo.get_active_rules = AsyncMock(return_value=[sample_risk_rule])
    repo.get_by_id = AsyncMock(return_value=sample_risk_rule)
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    return repo


@pytest.fixture
def mock_evaluate_risk_use_case():
    """モックリスク評価ユースケース。"""
    uc = AsyncMock()
    uc.check_daily_loss_limit = AsyncMock(return_value=True)
    uc.get_risk_status = AsyncMock(return_value={
        "is_trading_halted": False,
        "daily_pnl": Decimal("-5000"),
        "active_rules_count": 3,
        "violations": [],
    })
    return uc


@pytest.fixture
def mock_config_repository(sample_trading_config):
    """モック設定リポジトリ。"""
    repo = AsyncMock()
    repo.get_trading_config = AsyncMock(return_value=sample_trading_config)
    repo.save = AsyncMock()
    return repo


@pytest.fixture
def mock_manage_config_use_case(sample_trading_config):
    """モック設定管理ユースケース。"""
    uc = AsyncMock()
    uc.update_config = AsyncMock(return_value=sample_trading_config)
    uc.export_config = AsyncMock(return_value={
        "config_id": "cfg-001",
        "target_pairs": ["BTC/JPY"],
        "active_strategies": ["sma-001"],
    })
    uc.import_config = AsyncMock(return_value=sample_trading_config)
    return uc


@pytest.fixture
def app_with_risk_config(
    mock_risk_rule_repository,
    mock_evaluate_risk_use_case,
    mock_config_repository,
    mock_manage_config_use_case,
):
    """リスク・設定コントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.risk_config_controller import create_risk_config_router

    app = FastAPI()
    router = create_risk_config_router(
        risk_rule_repository=mock_risk_rule_repository,
        evaluate_risk_use_case=mock_evaluate_risk_use_case,
        config_repository=mock_config_repository,
        manage_config_use_case=mock_manage_config_use_case,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_risk_config):
    """テストクライアント。"""
    return TestClient(app_with_risk_config)


class TestGetRiskRulesEndpoint:
    """GET /api/v1/risk/rules のテスト。"""

    def test_get_risk_rules_returns_200(self, client):
        """リスクルール一覧取得で 200 を返す。"""
        response = client.get("/api/v1/risk/rules")
        assert response.status_code == 200

    def test_get_risk_rules_returns_list(self, client):
        """リスクルールがリスト形式で返る。"""
        response = client.get("/api/v1/risk/rules")
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

    def test_get_risk_rules_contains_rule_data(self, client):
        """リスクルールのフィールドが含まれる。"""
        response = client.get("/api/v1/risk/rules")
        data = response.json()
        assert "rule_id" in data[0]
        assert "threshold" in data[0]


class TestUpdateRiskRuleEndpoint:
    """PUT /api/v1/risk/rules/{id} のテスト。"""

    def test_update_risk_rule_returns_200(self, client):
        """リスクルール更新で 200 を返す。"""
        response = client.put(
            "/api/v1/risk/rules/rule-001",
            json={"threshold": "200000", "is_active": True},
        )
        assert response.status_code == 200

    def test_update_risk_rule_calls_repository(self, client, mock_risk_rule_repository):
        """リスクルール更新がリポジトリの update を呼び出す。"""
        client.put(
            "/api/v1/risk/rules/rule-001",
            json={"threshold": "200000", "is_active": True},
        )
        mock_risk_rule_repository.update.assert_called_once()

    def test_update_risk_rule_not_found_returns_404(self, client, mock_risk_rule_repository):
        """存在しないリスクルール更新で 404 を返す。"""
        mock_risk_rule_repository.get_by_id.return_value = None
        response = client.put(
            "/api/v1/risk/rules/nonexistent",
            json={"threshold": "200000"},
        )
        assert response.status_code == 404


class TestGetRiskStatusEndpoint:
    """GET /api/v1/risk/status のテスト。"""

    def test_get_risk_status_returns_200(self, client):
        """リスクステータス取得で 200 を返す。"""
        response = client.get("/api/v1/risk/status")
        assert response.status_code == 200

    def test_get_risk_status_has_required_fields(self, client):
        """リスクステータスのフィールドが含まれる。"""
        response = client.get("/api/v1/risk/status")
        data = response.json()
        assert "is_trading_halted" in data
        assert "active_rules_count" in data


class TestGetConfigEndpoint:
    """GET /api/v1/config のテスト。"""

    def test_get_config_returns_200(self, client):
        """設定取得で 200 を返す。"""
        response = client.get("/api/v1/config")
        assert response.status_code == 200

    def test_get_config_has_required_fields(self, client):
        """設定のフィールドが含まれる。"""
        response = client.get("/api/v1/config")
        data = response.json()
        assert "config_id" in data
        assert "version" in data


class TestUpdateConfigEndpoint:
    """PUT /api/v1/config のテスト。"""

    def test_update_config_returns_200(self, client):
        """設定更新で 200 を返す。"""
        response = client.put(
            "/api/v1/config",
            json={"active_strategies": ["sma-001", "new-strategy"]},
        )
        assert response.status_code == 200

    def test_update_config_calls_use_case(self, client, mock_manage_config_use_case):
        """設定更新がユースケースを呼び出す。"""
        client.put(
            "/api/v1/config",
            json={"active_strategies": ["sma-001"]},
        )
        mock_manage_config_use_case.update_config.assert_called()


class TestExportConfigEndpoint:
    """POST /api/v1/config/export のテスト。"""

    def test_export_config_returns_200(self, client):
        """設定エクスポートで 200 を返す。"""
        response = client.post("/api/v1/config/export")
        assert response.status_code == 200

    def test_export_config_returns_dict(self, client):
        """設定エクスポートが辞書を返す。"""
        response = client.post("/api/v1/config/export")
        data = response.json()
        assert isinstance(data, dict)

    def test_export_config_calls_use_case(self, client, mock_manage_config_use_case):
        """設定エクスポートがユースケースを呼び出す。"""
        client.post("/api/v1/config/export")
        mock_manage_config_use_case.export_config.assert_called_once()


class TestImportConfigEndpoint:
    """POST /api/v1/config/import のテスト。"""

    def test_import_config_returns_200(self, client):
        """設定インポートで 200 を返す。"""
        response = client.post(
            "/api/v1/config/import",
            json={"config_id": "cfg-001", "active_strategies": ["sma-001"]},
        )
        assert response.status_code == 200

    def test_import_config_calls_use_case(self, client, mock_manage_config_use_case):
        """設定インポートがユースケースを呼び出す。"""
        client.post(
            "/api/v1/config/import",
            json={"config_id": "cfg-001"},
        )
        mock_manage_config_use_case.import_config.assert_called_once()
