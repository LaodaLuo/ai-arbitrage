"""
配置管理系统

使用 Pydantic Settings 实现配置加载和验证
支持从环境变量和 YAML 文件加载配置
"""
import os
from pathlib import Path
from typing import Dict, Optional

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .constants import (
    DEFAULT_API_TIMEOUT,
    DEFAULT_DETECTION_INTERVAL,
    DEFAULT_HEALTH_CHECK_INTERVAL,
    DEFAULT_HEALTH_CHECK_PORT,
    DEFAULT_LOG_LEVEL,
    DEFAULT_LOG_RETENTION_DAYS,
    DEFAULT_LOG_ROTATION,
    DEFAULT_LONG_THRESHOLD,
    DEFAULT_MAX_RECONNECT_ATTEMPTS,
    DEFAULT_MAX_RECONNECT_DELAY,
    DEFAULT_MIN_PROFIT_PCT,
    DEFAULT_MIN_SIZE,
    DEFAULT_PROMETHEUS_PORT,
    DEFAULT_RATE_BURST,
    DEFAULT_RATE_LIMIT,
    DEFAULT_RECONNECT_DELAY,
    DEFAULT_SHORT_THRESHOLD,
)


class AppConfig(BaseSettings):
    """应用配置"""
    name: str = "ai-arbitrage"
    version: str = "1.0.0"
    environment: str = Field(default="production", alias="APP_ENV")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"  # 忽略额外的环境变量
    )


class TradingConfig(BaseSettings):
    """交易配置"""
    symbol: str = "BTC"
    maker_exchange: str = "edgex"
    taker_exchange: str = "lighter"

    # 阈值配置
    long_threshold: float = DEFAULT_LONG_THRESHOLD
    short_threshold: float = DEFAULT_SHORT_THRESHOLD
    min_size: float = DEFAULT_MIN_SIZE
    min_profit_pct: float = DEFAULT_MIN_PROFIT_PCT

    # 性能配置
    detection_interval: float = DEFAULT_DETECTION_INTERVAL
    orderbook_max_age: float = 5.0  # 订单簿最大年龄(秒)

    @field_validator("detection_interval")
    @classmethod
    def validate_detection_interval(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("detection_interval must be positive")
        return v


class ExchangeConfig(BaseSettings):
    """交易所配置"""
    api_url: str
    ws_url: str
    timeout: int = DEFAULT_API_TIMEOUT
    max_retries: int = 3
    rate_limit: int = DEFAULT_RATE_LIMIT
    rate_burst: int = DEFAULT_RATE_BURST

    # WebSocket 重连配置
    reconnect_delay: float = DEFAULT_RECONNECT_DELAY
    max_reconnect_delay: float = DEFAULT_MAX_RECONNECT_DELAY
    max_reconnect_attempts: int = DEFAULT_MAX_RECONNECT_ATTEMPTS


class EdgeXConfig(ExchangeConfig):
    """EdgeX 配置"""
    account_id: str = Field(alias="EDGEX_ACCOUNT_ID")
    stark_private_key: str = Field(alias="EDGEX_STARK_PRIVATE_KEY")
    api_url: str = Field(default="https://pro.edgex.exchange", alias="EDGEX_BASE_URL")
    ws_url: str = Field(default="wss://quote.edgex.exchange", alias="EDGEX_WS_URL")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


class LighterConfig(ExchangeConfig):
    """Lighter 配置"""
    api_key_private_key: str = Field(alias="API_KEY_PRIVATE_KEY")
    account_index: int = Field(default=0, alias="LIGHTER_ACCOUNT_INDEX")
    api_key_index: int = Field(default=0, alias="LIGHTER_API_KEY_INDEX")
    api_url: str = Field(
        default="https://mainnet.zklighter.elliot.ai",
        alias="LIGHTER_BASE_URL"
    )
    ws_url: str = Field(
        default="wss://mainnet.zklighter.elliot.ai/stream",
        alias="LIGHTER_WS_URL"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


class StorageConfig(BaseSettings):
    """存储配置"""
    type: str = "csv"  # csv | database
    data_dir: str = "./data/opportunities"

    @field_validator("type")
    @classmethod
    def validate_storage_type(cls, v: str) -> str:
        if v not in ["csv", "database"]:
            raise ValueError("storage type must be 'csv' or 'database'")
        return v


class MonitoringConfig(BaseSettings):
    """监控配置"""
    enabled: bool = True
    prometheus_port: int = Field(default=DEFAULT_PROMETHEUS_PORT, alias="PROMETHEUS_PORT")
    health_check_port: int = Field(
        default=DEFAULT_HEALTH_CHECK_PORT,
        alias="HEALTH_CHECK_PORT"
    )
    health_check_interval: int = DEFAULT_HEALTH_CHECK_INTERVAL

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


class LoggingConfig(BaseSettings):
    """日志配置"""
    level: str = Field(default=DEFAULT_LOG_LEVEL, alias="LOG_LEVEL")
    format: str = "json"  # json | text
    file: str = Field(default="./data/logs/app.log", alias="LOG_FILE")
    rotation: str = DEFAULT_LOG_ROTATION  # daily | weekly | monthly
    retention_days: int = DEFAULT_LOG_RETENTION_DAYS

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @field_validator("level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"log level must be one of {valid_levels}")
        return v_upper

    @field_validator("format")
    @classmethod
    def validate_log_format(cls, v: str) -> str:
        if v not in ["json", "text"]:
            raise ValueError("log format must be 'json' or 'text'")
        return v


class Settings:
    """主配置类"""

    def __init__(self, config_file: Optional[str] = None):
        """
        初始化配置

        Args:
            config_file: YAML 配置文件路径
        """
        self.config_file = config_file
        self._config_data = self._load_yaml_config()

        # 初始化各个配置模块
        self.app = AppConfig()
        self.trading = self._load_trading_config()
        self.exchanges = self._load_exchanges_config()
        self.storage = self._load_storage_config()
        self.monitoring = MonitoringConfig()
        self.logging = LoggingConfig()

    def _load_yaml_config(self) -> Dict:
        """加载 YAML 配置文件"""
        if not self.config_file:
            # 默认配置文件路径
            default_config = Path(__file__).parent.parent.parent / "config" / "config.yaml"
            if default_config.exists():
                self.config_file = str(default_config)
            else:
                return {}

        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except FileNotFoundError:
            return {}
        except yaml.YAMLError as e:
            raise ValueError(f"Failed to parse YAML config: {e}") from e

    def _load_trading_config(self) -> TradingConfig:
        """加载交易配置"""
        trading_data = self._config_data.get("trading", {})
        return TradingConfig(**trading_data)

    def _load_exchanges_config(self) -> Dict[str, ExchangeConfig]:
        """加载交易所配置"""
        exchanges_data = self._config_data.get("exchanges", {})
        exchanges = {}

        # EdgeX
        if "edgex" in exchanges_data:
            edgex_data = exchanges_data["edgex"]
            exchanges["edgex"] = EdgeXConfig(**edgex_data)
        else:
            exchanges["edgex"] = EdgeXConfig()

        # Lighter
        if "lighter" in exchanges_data:
            lighter_data = exchanges_data["lighter"]
            exchanges["lighter"] = LighterConfig(**lighter_data)
        else:
            exchanges["lighter"] = LighterConfig()

        return exchanges

    def _load_storage_config(self) -> StorageConfig:
        """加载存储配置"""
        storage_data = self._config_data.get("storage", {})
        return StorageConfig(**storage_data)

    def get_exchange_config(self, exchange_name: str) -> Optional[ExchangeConfig]:
        """获取指定交易所的配置"""
        return self.exchanges.get(exchange_name)


def load_settings(config_file: Optional[str] = None) -> Settings:
    """
    加载配置

    Args:
        config_file: YAML 配置文件路径

    Returns:
        Settings 实例
    """
    return Settings(config_file)
