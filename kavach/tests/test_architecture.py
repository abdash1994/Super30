"""Fitness tests for ADR 0001 (monolith first) and the release number.

The ADR says KAVACH is one deployable whose modules talk through function
calls. These tests fail if code drifts away from that without the ADR being
updated in the same pull request.
"""

import ast
import re
from pathlib import Path

from app import __version__

KAVACH_DIR = Path(__file__).resolve().parent.parent
APP_DIR = KAVACH_DIR / "app"
ADR = KAVACH_DIR / "docs" / "adr" / "0001-monolith-first.md"
CHANGELOG = KAVACH_DIR.parent / "CHANGELOG.md"

HTTP_CLIENTS = ("httpx", "requests", "aiohttp", "urllib.request")


def app_files():
    return sorted(APP_DIR.rglob("*.py"))


def imported_modules(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def fastapi_constructions(path: Path) -> int:
    count = 0
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if name == "FastAPI":
                count += 1
    return count


def test_only_one_fastapi_app_is_created():
    found = {p.relative_to(KAVACH_DIR).as_posix(): fastapi_constructions(p) for p in app_files()}
    found = {path: n for path, n in found.items() if n}
    assert found == {"app/main.py": 1}, (
        f"ADR 0001: one deployable, one FastAPI app. Found: {found}"
    )


def test_app_never_calls_itself_over_http():
    offenders = []
    for path in app_files():
        for module in imported_modules(path):
            if any(module == c or module.startswith(c + ".") for c in HTTP_CLIENTS):
                offenders.append(f"{path.relative_to(KAVACH_DIR)} imports {module}")
    assert not offenders, (
        "ADR 0001: modules talk through function calls, not HTTP. " + "; ".join(offenders)
    )


def test_one_dependency_list_for_the_service():
    # kavach/agent_tool/ is a separate client of the API, not part of the service.
    lists = [
        p.relative_to(KAVACH_DIR).as_posix()
        for p in KAVACH_DIR.rglob("requirements*.txt")
        if "agent_tool" not in p.parts and ".venv" not in p.parts
    ]
    assert lists == ["requirements.txt"]


def test_adr_has_required_sections():
    text = ADR.read_text()
    assert "**Status:** Accepted" in text
    for heading in ("## Context", "## Decision", "## Consequences", "## Revisit when"):
        assert heading in text, f"ADR 0001 is missing '{heading}'"


def test_adr_is_linked_from_the_kavach_readme():
    assert "docs/adr/0001-monolith-first.md" in (KAVACH_DIR / "README.md").read_text()


def test_build_number_matches_latest_changelog_release():
    # /v1/status reports __version__ as "build"; it must be the release we shipped.
    releases = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", CHANGELOG.read_text(), re.MULTILINE)
    assert releases, "no releases found in CHANGELOG.md"
    assert __version__ == releases[0]
