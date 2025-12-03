"""Health check module"""
import time
from dataclasses import dataclass
from enum import Enum
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Callable, Dict, Optional

from src.config.constants import EngineState
from src.utils.logger import get_logger

logger = get_logger(__name__)


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


@dataclass
class ComponentHealth:
    name: str
    status: HealthStatus
    message: str
    last_check_time: float


class HealthChecker:
    """Health checker with HTTP endpoints"""

    def __init__(self, port: int = 8080, enabled: bool = True, check_interval: float = 10.0):
        self.port = port
        self.enabled = enabled
        self.check_interval = check_interval
        self._components: Dict[str, ComponentHealth] = {}
        self._server: Optional[HTTPServer] = None
        self._server_thread: Optional[Thread] = None
        self._engine_state_callback: Optional[Callable[[], EngineState]] = None
        logger.info("Initialize health checker", port=port, enabled=enabled)

    def register_component(self, name: str, status: HealthStatus = HealthStatus.UNKNOWN, message: str = "") -> None:
        self._components[name] = ComponentHealth(
            name=name, status=status, message=message, last_check_time=time.time()
        )
        logger.debug("Register health check component", component=name)

    def update_component_status(self, name: str, status: HealthStatus, message: str = "") -> None:
        if name not in self._components:
            self.register_component(name, status, message)
        else:
            self._components[name].status = status
            self._components[name].message = message
            self._components[name].last_check_time = time.time()

    def set_engine_state_callback(self, callback: Callable[[], EngineState]) -> None:
        self._engine_state_callback = callback

    def check_health(self) -> Dict:
        engine_state = None
        if self._engine_state_callback:
            try:
                engine_state = self._engine_state_callback()
            except Exception as e:
                logger.error("Get engine state failed", error=str(e))

        unhealthy = []
        degraded = []
        for comp in self._components.values():
            if comp.status == HealthStatus.UNHEALTHY:
                unhealthy.append(comp.name)
            elif comp.status == HealthStatus.DEGRADED:
                degraded.append(comp.name)

        if unhealthy:
            overall = HealthStatus.UNHEALTHY
        elif degraded:
            overall = HealthStatus.DEGRADED
        elif engine_state in [EngineState.MONITORING, EngineState.READY]:
            overall = HealthStatus.HEALTHY
        else:
            overall = HealthStatus.DEGRADED

        return {
            "status": overall.value,
            "timestamp": time.time(),
            "engine_state": engine_state.value if engine_state and hasattr(engine_state, "value") else "unknown",
            "components": {
                name: {
                    "status": c.status.value,
                    "message": c.message,
                    "last_check": c.last_check_time,
                }
                for name, c in self._components.items()
            },
            "unhealthy_components": unhealthy,
            "degraded_components": degraded,
        }

    def check_ready(self) -> Dict:
        engine_state = None
        if self._engine_state_callback:
            try:
                engine_state = self._engine_state_callback()
            except Exception as e:
                logger.error("Get engine state failed", error=str(e))

        is_ready = engine_state in [EngineState.MONITORING, EngineState.READY] if engine_state else False
        for comp in self._components.values():
            if comp.status == HealthStatus.UNHEALTHY:
                is_ready = False
                break

        return {
            "ready": is_ready,
            "timestamp": time.time(),
            "engine_state": engine_state.value if engine_state and hasattr(engine_state, "value") else "unknown",
        }

    def check_live(self) -> Dict:
        engine_state = None
        if self._engine_state_callback:
            try:
                engine_state = self._engine_state_callback()
            except Exception as e:
                logger.error("Get engine state failed", error=str(e))

        is_alive = engine_state not in [EngineState.ERROR, EngineState.STOPPED] if engine_state else True

        return {
            "alive": is_alive,
            "timestamp": time.time(),
            "engine_state": engine_state.value if engine_state and hasattr(engine_state, "value") else "unknown",
        }

    def start_server(self) -> None:
        if not self.enabled or self._server:
            return

        try:
            health_checker = self

            class HealthCheckHandler(BaseHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

                def do_GET(self):
                    import json

                    if self.path == "/health":
                        response = health_checker.check_health()
                        status_code = 200 if response["status"] == HealthStatus.HEALTHY.value else 503
                    elif self.path == "/ready":
                        response = health_checker.check_ready()
                        status_code = 200 if response["ready"] else 503
                    elif self.path == "/live":
                        response = health_checker.check_live()
                        status_code = 200 if response["alive"] else 503
                    else:
                        response = {"error": "Not found"}
                        status_code = 404

                    self.send_response(status_code)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(response, indent=2).encode())

            self._server = HTTPServer(("0.0.0.0", self.port), HealthCheckHandler)
            self._server_thread = Thread(target=self._server.serve_forever, daemon=True)
            self._server_thread.start()
            logger.info("Start health check server", port=self.port)

        except Exception as e:
            logger.error("Start health check server failed", error=str(e))

    def stop_server(self) -> None:
        if self._server:
            logger.info("Stop health check server")
            self._server.shutdown()
            self._server = None
            self._server_thread = None

    def get_stats(self) -> Dict:
        return {
            "enabled": self.enabled,
            "port": self.port,
            "server_running": self._server is not None,
            "components_count": len(self._components),
            "components": list(self._components.keys()),
        }

    def __repr__(self) -> str:
        return f"<HealthChecker(enabled={self.enabled}, port={self.port})>"
