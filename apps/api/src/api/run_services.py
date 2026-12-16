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


async def run_services() -> int:
    """Run the API and Arq worker together and supervise their lifecycles."""
    port = os.environ.get("PORT", "8000")
    worker = await asyncio.create_subprocess_exec(
        _worker_executable(),
        "api.jobs.worker.WorkerSettings",
    )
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
        )
    except BaseException:
        await _stop_process(worker)
        raise

    loop = asyncio.get_running_loop()
    shutdown_requested = asyncio.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, shutdown_requested.set)

    worker_wait = asyncio.create_task(worker.wait())
    api_wait = asyncio.create_task(api.wait())
    shutdown_wait = asyncio.create_task(shutdown_requested.wait())

    try:
        done, _ = await asyncio.wait(
            {worker_wait, api_wait, shutdown_wait},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if shutdown_wait in done:
            logger.info("Shutdown requested; stopping API and worker")
            return_code = 0
        else:
            exited = worker if worker_wait in done else api
            return_code = exited.returncode or 1
            if exited.returncode == 0:
                logger.error("A supervised service exited unexpectedly")

        await asyncio.gather(_stop_process(worker), _stop_process(api))
        return return_code
    finally:
        for task in (worker_wait, api_wait, shutdown_wait):
            if not task.done():
                task.cancel()
        await asyncio.gather(
            worker_wait,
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
