"""Load and smoke-check the native OR-Tools CP-SAT runtime."""
from __future__ import annotations

import os
import re
from pathlib import Path


def _load_error(exc: BaseException) -> RuntimeError:
    message = " ".join(str(exc).split())
    missing_library = re.search(
        r"([\w.+-]+\.so(?:\.\d+)*: cannot open shared object file[^)]*)", message
    )
    if missing_library:
        detail = missing_library.group(1)
    else:
        detail = f"{type(exc).__name__}: {message[:220]}" if message else type(exc).__name__
    if os.name == "nt":
        guidance = (
            "On Windows, use 64-bit Python 3.11–3.14 and rebuild this project's "
            "environment with `uv sync --locked`."
        )
    elif Path("/etc/NIXOS").is_file():
        guidance = (
            "On NixOS, run the app and its workers inside this repository's nix-shell "
            "so the required native libraries are available."
        )
    else:
        guidance = "Check that this environment has the native runtime libraries required by OR-Tools."
    return RuntimeError(
        "The OR-Tools CP-SAT solver could not load: " + detail +
        ". " + guidance
    )


def load_cp_model():
    """Import CP-SAT and replace opaque native-loader failures with setup guidance."""
    try:
        from ortools.sat.python import cp_model
    except (ImportError, OSError) as exc:
        raise _load_error(exc) from exc
    return cp_model


def check_cp_sat_runtime() -> None:
    """Run one trivial solve to verify that native solver libraries also execute."""
    cp_model = load_cp_model()
    model = cp_model.CpModel()
    value = model.new_bool_var("runtime_check")
    model.add(value == 1)
    solver = cp_model.CpSolver()
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError(
            "The OR-Tools CP-SAT solver loaded but failed its startup check "
            f"(status {solver.status_name(status)})."
        )
