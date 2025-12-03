"""
日志管理器

使用 structlog 实现结构化日志
支持 JSON 和文本格式
支持日志轮转
"""
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional

import structlog


def setup_logging(
    level: str = "INFO",
    log_format: str = "json",
    log_file: Optional[str] = None,
    rotation: str = "daily",
    retention_days: int = 30,
) -> None:
    """
    配置日志系统

    Args:
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_format: 日志格式 (json, text)
        log_file: 日志文件路径
        rotation: 轮转策略 (daily, weekly, monthly)
        retention_days: 保留天数
    """
    # 配置标准 logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )

    # 如果指定了日志文件，添加文件处理器
    if log_file:
        _setup_file_handler(log_file, level, rotation, retention_days)

    # 配置 structlog 处理器
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    # 根据格式选择最终处理器
    if log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    # 配置 structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # 抑制第三方库的详细日志
    _suppress_noisy_loggers()


def _setup_file_handler(
    log_file: str,
    level: str,
    rotation: str,
    retention_days: int,
) -> None:
    """
    设置文件日志处理器

    Args:
        log_file: 日志文件路径
        level: 日志级别
        rotation: 轮转策略
        retention_days: 保留天数
    """
    # 确保日志目录存在
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建轮转文件处理器
    if rotation == "daily":
        when = "midnight"
        interval = 1
    elif rotation == "weekly":
        when = "W0"  # 每周一
        interval = 1
    elif rotation == "monthly":
        when = "midnight"
        interval = 30
    else:
        when = "midnight"
        interval = 1

    handler = logging.handlers.TimedRotatingFileHandler(
        filename=log_file,
        when=when,
        interval=interval,
        backupCount=retention_days,
        encoding="utf-8",
    )

    handler.setLevel(getattr(logging, level.upper()))

    # 添加到根 logger
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)


def _suppress_noisy_loggers() -> None:
    """抑制第三方库的详细日志"""
    noisy_loggers = [
        "urllib3",
        "requests",
        "websockets",
        "asyncio",
        "aiohttp",
    ]

    for logger_name in noisy_loggers:
        logging.getLogger(logger_name).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    获取 logger 实例

    Args:
        name: logger 名称（通常使用 __name__）

    Returns:
        structlog logger 实例
    """
    return structlog.get_logger(name)


# 便捷函数
def bind_context(**kwargs) -> None:
    """
    绑定上下文信息到当前线程/协程的所有日志

    Example:
        bind_context(user_id="123", request_id="abc")
        logger.info("User logged in")  # 自动包含 user_id 和 request_id
    """
    structlog.contextvars.bind_contextvars(**kwargs)


def unbind_context(*keys) -> None:
    """
    解绑上下文信息

    Example:
        unbind_context("user_id", "request_id")
    """
    structlog.contextvars.unbind_contextvars(*keys)


def clear_context() -> None:
    """清除所有上下文信息"""
    structlog.contextvars.clear_contextvars()
