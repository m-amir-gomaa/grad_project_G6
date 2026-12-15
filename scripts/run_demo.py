"""Start an isolated, preloaded demo workspace and its local browser app."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import tempfile
from threading import Thread
import time

import uvicorn

from timetabling.app import create_app
from timetabling.cli import Client
from timetabling.solver_runtime import check_cp_sat_runtime

ROOT = Path(__file__).resolve().parents[1]
WORKSPACES = ROOT / "examples" / "tanta-demo" / "workspaces"


@contextmanager
def serve(database: Path, port: int):
    """Bind first, then let Uvicorn serve the app on the owned loopback socket."""
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("127.0.0.1", port))
        listener.listen(128)
    except OSError:
        listener.close()
        raise

    base = f"http://127.0.0.1:{listener.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(
        create_app(database), host="127.0.0.1", port=port, log_level="warning", access_log=False
    ))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("The demo server stopped before it was ready.")
            time.sleep(0.05)
        else:
            raise RuntimeError("The demo server did not become ready in time.")
        yield base, server, thread
    finally:
        server.should_exit = True
        thread.join(10)
        listener.close()


def seed(client: Client, workspace: str) -> dict:
    if workspace == "synthetic":
        return client.request("/api/demo", {"revision": 0})

    folder = WORKSPACES / workspace
    setup = json.loads((folder / "setup.json").read_text(encoding="utf-8"))
    registrations = {
        str(year): path.read_text(encoding="utf-8")
        for year in range(1, 5)
        if (path := folder / f"students-year-{year}.csv").is_file()
    }
    return client.request("/api/workspace/import", {
        "setup": setup, "registration_csv": registrations, "revision": 0,
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", choices=("synthetic", "first", "second", "summer"),
                        default="synthetic", help="demo dataset to load (default: synthetic)")
    parser.add_argument("--port", type=int, default=8765, help="loopback port (default: 8765; use 0 for automatic)")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535.")

    if not (ROOT / "web" / "dist" / "index.html").is_file():
        parser.error("Build the browser app first with npm run build --prefix web.")
    try:
        check_cp_sat_runtime()
    except RuntimeError as exc:
        parser.exit(1, f"{exc}\n")

    try:
        with tempfile.TemporaryDirectory(prefix="g6-demo-") as directory:
            database = Path(directory) / "demo.sqlite"
            with serve(database, args.port) as (base, _server, thread):
                state = seed(Client(base), args.workspace)
                print(f"Loaded {args.workspace} demo: {len(state['setup']['courses'])} courses, "
                      f"{len(state['students'])} synthetic registrations.")
                print(f"Open {base}/#students")
                print("Use Settings, Generate, and Review to walk through the live app. Ctrl+C stops it.")
                thread.join()
    except OSError as exc:
        parser.exit(1, f"Could not start the demo server: {exc}. Choose another port with --port.\n")
    except KeyboardInterrupt:
        print("\nDemo stopped.")


if __name__ == "__main__":
    main()
