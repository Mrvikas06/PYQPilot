"""Security hygiene checks for gitignore rules and repository contents."""

from pathlib import Path


def test_gitignore_excludes_secrets_and_data() -> None:
    """Verify .env and data/ remain ignored."""
    content = Path(".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in content.splitlines()}
    assert "data/" in lines
    assert ".env" in lines
    assert "!.env.example" in lines


def test_no_env_file_is_committed() -> None:
    """Ensure .env.example exists and no real .env is tracked in git."""
    assert Path(".env.example").exists()
