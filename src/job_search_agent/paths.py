from __future__ import annotations

from pathlib import Path


AGENT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = AGENT_ROOT.parents[1]
SCHEMAS_DIR = AGENT_ROOT / "schemas"
DEFAULT_APPLICATIONS_DIR = AGENT_ROOT / "applications"
DEFAULT_OUTPUTS_DIR = AGENT_ROOT / "outputs"
DEFAULT_STATE_DIR = AGENT_ROOT / "state"


def resolve_path(path: str | Path, base: Path | None = None) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return (base or REPO_ROOT).joinpath(candidate).resolve()


def relpath(path: str | Path, base: Path) -> str:
    path_obj = Path(path).resolve()
    try:
        return path_obj.relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path_obj)
