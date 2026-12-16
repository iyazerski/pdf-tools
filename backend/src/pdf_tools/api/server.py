import uvicorn

from pdf_tools.api.app import create_app
from pdf_tools.config.settings import Settings


def run() -> None:
    """Start the server with proxy header handling left to the application."""
    settings = Settings()
    host, port = settings.bind_addr.rsplit(":", 1)

    uvicorn.run(
        create_app(settings),
        host=host.strip("[]"),
        port=int(port),
        log_level="warning" if settings.log_level == "warn" else settings.log_level,
        proxy_headers=False,
        timeout_graceful_shutdown=20,
    )
