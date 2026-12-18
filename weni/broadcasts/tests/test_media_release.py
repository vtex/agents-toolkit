"""Release notes for inline broadcast media."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_version_changelog_and_docs_announce_media_files():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    docs = (ROOT / "docs" / "user-guide" / "broadcasts.md").read_text(encoding="utf-8")

    assert 'version = "2.11.0"' in pyproject

    added_at = changelog.index("## [2.11.0]")
    added = changelog[added_at : changelog.index("## [2.10.1]")]
    assert "### Added" in added
    assert "media files" in added.lower() or "files" in added.lower()

    section_at = docs.index("## Sending media files")
    section = docs[section_at : docs.index("## Sending Multiple Messages")]
    assert "files" in section
    assert "3.115.0" in section
    assert "10" in section
    assert "100 MiB" in section
