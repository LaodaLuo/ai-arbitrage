"""
AI-Arbitrage 主入口

启动套利引擎并运行监控循环
"""
import asyncio
import signal
import sys
from pathlib import Path

from src.config.settings import Settings
from src.core.engine import ArbitrageEngine
from src.data.storage import CSVStorage
from src.exchanges.edgex.client import EdgeXClient
from src.exchanges.lighter.client import LighterClient
from src.monitoring.health_check import HealthChecker
from src.monitoring.metrics import MetricsCollector
from src.utils.logger import get_logger

logger = get_logger(__name__)


async def main():
    """主函数"""
    logger.info("启动 AI-Arbitrage 系统")

    # 加载配置
    try:
        settings = Settings()
        logger.info(
            "配置加载成功",
            symbol=settings.trading.symbol,
            env=settings.app.environment,
        )
    except Exception as e:
        logger.error("配置加载失败", error=str(e))
        sys.exit(1)

    # 创建数据目录
    data_dir = Path(settings.storage.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    logger.info("数据目录已准备", path=str(data_dir))

    # 初始化组件
    storage = CSVStorage(
        data_dir=settings.storage.data_dir,
    )

    metrics_collector = MetricsCollector(
        enabled=settings.monitoring.enabled,
        port=settings.monitoring.prometheus_port,
    )

    health_checker = HealthChecker(
        enabled=settings.monitoring.enabled,
        port=settings.monitoring.health_check_port,
    )

    # 创建引擎
    engine = ArbitrageEngine(
        settings=settings,
        storage=storage,
        metrics_collector=metrics_collector,
        health_checker=health_checker,
    )

    # 添加交易所
    try:
        # EdgeX
        if "edgex" in settings.exchanges:
            edgex_config = settings.exchanges["edgex"]
            edgex = EdgeXClient({
                "account_id": edgex_config.account_id,
                "stark_private_key": edgex_config.stark_private_key,
                "api_url": edgex_config.api_url,
                "ws_url": edgex_config.ws_url,
            })
            engine.add_exchange(edgex)
            logger.info("添加交易所: EdgeX")

        # Lighter
        if "lighter" in settings.exchanges:
            lighter_config = settings.exchanges["lighter"]
            lighter = LighterClient({
                "api_key_private_key": lighter_config.api_key_private_key,
                "account_index": lighter_config.account_index,
                "api_key_index": lighter_config.api_key_index,
                "api_url": lighter_config.api_url,
                "ws_url": lighter_config.ws_url,
            })
            engine.add_exchange(lighter)
            logger.info("添加交易所: Lighter")

    except Exception as e:
        logger.error("添加交易所失败", error=str(e))
        sys.exit(1)

    # 设置信号处理
    def signal_handler(sig, frame):
        logger.info("收到停止信号", signal=sig)
        asyncio.create_task(engine.stop())

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 启动引擎
    try:
        await engine.start()
    except KeyboardInterrupt:
        logger.info("收到键盘中断")
    except Exception as e:
        logger.error("引擎运行异常", error=str(e), exc_info=True)
        sys.exit(1)
    finally:
        # 清理
        logger.info("关闭系统")
        await storage.close()
        # 注意: MetricsCollector 和 HealthChecker 会在引擎停止时自动清理

    logger.info("AI-Arbitrage 系统已停止")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("程序被用户中断")
    except Exception as e:
        logger.error("程序异常退出", error=str(e), exc_info=True)
        sys.exit(1)
