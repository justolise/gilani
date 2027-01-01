"""Run the FastAPI web server and Arq worker in one Render Free service.

Render's free tier supports web services, not standalone background workers.
This small supervisor keeps both processes on the same free web instance.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
from pathlib import Path

logger = logging.getLogger("api.run_services")


_WORKER_ONLY_ENV_KEYS = ("OUTBOX_WORKER_DATABASE_URL", "OUTBOX_WORKER_LOGIN_ROLE")


def _worker_environment() -> dict[str, str]:
    """Return the supervisor environment for the isolated Arq worker child."""
    return os.environ.copy()


def _api_environment() -> dict[str, str]:
    """Remove privileged outbox-worker credentials before starting Uvicorn."""
    environment = os.environ.copy()
    for key in _WORKER_ONLY_ENV_KEYS:
        environment.pop(key, None)
    return environment


def _worker_executable() -> str:
    """Return the Arq CLI installed alongside the active Python interpreter."""
    executable = Path(sys.executable).with_name("arq")
    if not executable.is_file():
        raise RuntimeError(f"Arq executable was not found: {executable}")
    return str(executable)


async def _stop_process(process: asyncio.subprocess.Process) -> None:
    """Stop a child process gracefully, then force-stop it if it will not exit."""
    if process.returncode is not None:
        return

    process.terminate()
    try:
        await asyncio.wait_for(process.wait(), timeout=10)
    except TimeoutError:
        logger.warning("Child process %s did not stop; killing it", process.pid)
        process.kill()
        await process.wait()


async def _supervise_worker(shutdown_requested: asyncio.Event) -> None:
    """Run the Arq worker and restart it with backoff without killing the API."""
    backoff_seconds = 10
    while not shutdown_requested.is_set():
        worker = await asyncio.create_subprocess_exec(
            _worker_executable(),
            "api.jobs.worker.WorkerSettings",
            env=_worker_environment(),
        )
        worker_wait = asyncio.create_task(worker.wait())
        shutdown_wait = asyncio.create_task(shutdown_requested.wait())
        try:
            done, _ = await asyncio.wait(
                {worker_wait, shutdown_wait},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if shutdown_wait in done:
                await _stop_process(worker)
                return

            exit_code = worker.returncode
            logger.error(
                "Arq worker exited with code %s; retrying in %ss (API stays up)",
                exit_code,
                backoff_seconds,
            )
        finally:
            for task in (worker_wait, shutdown_wait):
                if not task.done():
                    task.cancel()
            await asyncio.gather(worker_wait, shutdown_wait, return_exceptions=True)

        try:
            await asyncio.wait_for(shutdown_requested.wait(), timeout=backoff_seconds)
            return
        except TimeoutError:
            backoff_seconds = min(backoff_seconds * 2, 300)


async def run_services() -> int:
    """Run the API and Arq worker together and supervise their lifecycles."""
    port = os.environ.get("PORT", "8000")
    loop = asyncio.get_running_loop()
    shutdown_requested = asyncio.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, shutdown_requested.set)

    worker_supervisor = asyncio.create_task(_supervise_worker(shutdown_requested))
    try:
        api = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "uvicorn",
            "api.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
            env=_api_environment(),
        )
    except BaseException:
        shutdown_requested.set()
        await worker_supervisor
        raise

    api_wait = asyncio.create_task(api.wait())
    shutdown_wait = asyncio.create_task(shutdown_requested.wait())

    try:
        done, _ = await asyncio.wait(
            {api_wait, shutdown_wait},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if shutdown_wait in done:
            logger.info("Shutdown requested; stopping API and worker")
            return_code = 0
        else:
            return_code = api.returncode or 1
            if api.returncode == 0:
                logger.error("API server exited unexpectedly")

        shutdown_requested.set()
        await asyncio.gather(_stop_process(api), worker_supervisor)
        return return_code
    finally:
        for task in (api_wait, shutdown_wait):
            if not task.done():
                task.cancel()
        await asyncio.gather(
            api_wait,
            shutdown_wait,
            return_exceptions=True,
        )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    raise SystemExit(asyncio.run(run_services()))


if __name__ == "__main__":
    main()
