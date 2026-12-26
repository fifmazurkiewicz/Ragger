"""scripts/check-secrets.sh: staged secrets block the commit and are never printed."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check-secrets.sh"
# Built at runtime so that neither gitleaks nor the script flags this file.
FAKE = "Ab3" * 14


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def check(
    repo: Path, name: str, text: str, path: str = ""
) -> subprocess.CompletedProcess[str]:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text)
    subprocess.run(["git", "-C", str(repo), "add", "-f", name], check=True)
    bash = shutil.which("bash")
    assert bash
    env = {"PATH": path or "/usr/bin:/bin", "HOME": str(repo)}
    return subprocess.run(
        [bash, str(SCRIPT)],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("a.py", "x = '" + "sk-" + "or-v1-" + FAKE + "'"),
        ("a.py", "x = '" + "sk-" + "ant-" + FAKE + "'"),
        ("a.txt", "pk-" + "lf-" + FAKE),
        ("a.txt", "AI" + "za" + FAKE[:35]),
        ("a.txt", "AK" + "IA" + "A1B2" * 4),
        ("a.txt", "gh" + "p_" + FAKE),
        ("a.txt", "-----BEGIN " + "PRIVATE KEY-----"),
        ("compose.yaml", "  COHERE_API_KEY" + ": " + FAKE[:20]),
        ("a.py", "pass" + 'word = "' + FAKE[:12] + '"'),
        ("config.json", '{"value": "' + FAKE + '"}'),
    ],
)
def test_staged_secret_blocks_without_printing_it(
    repo: Path, name: str, line: str
) -> None:
    result = check(repo, name, f"first\n{line}\n")

    assert result.returncode == 1
    assert f"{name}:2:" in result.stderr
    assert FAKE[:12] not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "name", [".env", "sub/.env.local", "server.pem", "backup.dump"]
)
def test_forbidden_file_blocks(repo: Path, name: str) -> None:
    result = check(repo, name, "nothing\n")

    assert result.returncode == 1
    assert name in result.stderr


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (".env.example", "OPENROUTER_API_KEY=\nDB_PASSWORD=\n"),
        ("a.py", "api_key = settings.openrouter_api_key\n"),
        ("compose.yaml", "  API_KEY: ${API_KEY}\n"),
        ("docs.md", "set OPENROUTER_API_KEY=<your key> locally\n"),
        ("ci.yml", "      - run: uv sync --frozen\n"),
    ],
)
def test_empty_placeholders_and_references_pass(
    repo: Path, name: str, text: str
) -> None:
    result = check(repo, name, text)

    assert result.returncode == 0, result.stderr


def test_gitleaks_finding_blocks(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    bin_dir = tmp_path_factory.mktemp("bin")
    stub = bin_dir / "gitleaks"
    stub.write_text('#!/bin/sh\n[ "$2" = "--help" ] && exit 0\nexit 1\n')
    stub.chmod(0o755)

    result = check(repo, "a.txt", "harmless\n", path=f"{bin_dir}:/usr/bin:/bin")

    assert result.returncode == 1
    assert "gitleaks" in result.stderr
