"""Windows-only local production profile. The development entry point is unchanged."""
import argparse
import asyncio
from contextlib import suppress
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import sys
import time

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "local-production"
STOP = DATA / "stop.request"
HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"
LOG = logging.getLogger("andaaz")


def configure():
    # Set before backend, model or dotenv imports. Never inherit a remote storage mode.
    os.environ.update(
        PYTHON_DOTENV_DISABLED="1", ANDAAZ_DATA_DIR=str(DATA),
        ANDAAZ_STORAGE="local", ANDAAZ_TRANSCRIBER="local",
        ANDAAZ_TELUGU_MODEL="indicconformer", ANDAAZ_WHISPER_MODEL="base",
        ANDAAZ_AGENT_PROVIDER="ollama", OLLAMA_HOST="http://127.0.0.1:11434",
        OLLAMA_MODEL="llama3.2:latest", ANDAAZ_FRAME_INTERVAL="10",
        ANDAAZ_MAX_UPLOAD_MB="200", AWS_EC2_METADATA_DISABLED="true",
        HF_HOME=str(ROOT / ".venv" / "hf"), HF_HUB_OFFLINE="1",
        OTEL_SDK_DISABLED="true", PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
    )
    # Disallow accidental non-local network calls even from optional Python providers.
    def local_only(event, args):
        if event == "socket.connect" and isinstance(args[1], tuple):
            if args[1][0] not in (HOST, "::1"):
                raise PermissionError("Local production accepts loopback connections only")
    sys.addaudithook(local_only)


class SafeLog(logging.Formatter):
    def formatException(self, exc_info):
        return exc_info[0].__name__


def logging_setup():
    handler = RotatingFileHandler(DATA / "application.log", maxBytes=2_000_000,
                                  backupCount=4, encoding="utf-8")
    handler.setFormatter(SafeLog("%(asctime)s %(levelname)s %(name)s %(message)s"))
    for name in ("andaaz", "uvicorn"):
        logger = logging.getLogger(name)
        logger.handlers = [handler]
        logger.propagate = False
        logger.setLevel(logging.INFO)


def application():
    from fastapi.responses import JSONResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from backend.main import app
    from backend import config
    if config.STORAGE != "local" or config.TRANSCRIBER != "local" or config.DATA != DATA:
        raise RuntimeError("Local profile configuration mismatch")
    app.state.pdf_archive = DATA / "pdfs"
    from threading import Lock
    app.state.processing_lock = Lock()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    @app.middleware("http")
    async def local_requests(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in {URL, f"http://localhost:{PORT}"}:
            return JSONResponse({"detail": "Only local access is permitted."}, status_code=403)
        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            LOG.error("Request failed (%s)", type(exc).__name__)
            return JSONResponse({"detail": "Local request failed. Check the application log."}, status_code=500)
        route = request.scope.get("route")
        if route or response.status_code >= 400:
            LOG.info("%s %s %d %.2fs", request.method, getattr(route, "path", "unknown"),
                     response.status_code, time.monotonic() - start)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    return app


async def serve(sock):
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(
        application(), host=HOST, port=PORT, workers=1, reload=False,
        proxy_headers=False, server_header=False, access_log=False, log_config=None,
        timeout_keep_alive=5, lifespan="on",
    ))

    async def watch():
        while not STOP.exists():
            await asyncio.sleep(.5)
        server.should_exit = True

    watcher = asyncio.create_task(watch())
    try:
        await server.serve(sockets=[sock])
    finally:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status"], default="start", nargs="?")
    action = parser.parse_args().action
    if action != "start":
        import httpx
        try:
            response = httpx.get(URL + "/api/config", trust_env=False, timeout=5)
            if response.json().get("storage") != "local" or not (DATA / "running").exists():
                raise ValueError
        except (httpx.HTTPError, ValueError):
            sys.exit("Local profile unavailable.")
        if action == "stop":
            STOP.touch()
            print("Stop requested. Running jobs will finish before exit.")
        else:
            print("Running", URL, response.json())
        return
    configure()
    DATA.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        # Refuse duplicate startup before initializing SQLite or touching job state.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((HOST, PORT))
        logging_setup()
        STOP.unlink(missing_ok=True)
        marker = DATA / "running"
        marker.write_text(str(os.getpid()), encoding="ascii")
        try:
            print(f"Andaaz Se {URL} | {DATA}", flush=True)
            asyncio.run(serve(sock))
        except Exception as exc:
            LOG.error("Startup or runtime failure (%s)", type(exc).__name__)
            raise
        finally:
            marker.unlink(missing_ok=True)
            STOP.unlink(missing_ok=True)
            LOG.info("Local server stopped")


if __name__ == "__main__":
    main()
