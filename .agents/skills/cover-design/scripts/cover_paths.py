"""Shared naming rules for generated cover files."""

from pathlib import Path


def validate_slug(slug: str) -> str:
    if (not isinstance(slug, str) or not slug.strip() or slug.strip() in {".", ".."}
            or "/" in slug or "\\" in slug or not slug.isprintable()):
        raise SystemExit("ERROR: slug must be a non-empty filename stem without path separators.")
    return slug


def output_path(directory: Path, slug: str, suffix: str, extension: str) -> Path:
    stem = validate_slug(slug)
    if not stem.endswith("-" + suffix):
        stem += "-" + suffix
    path = directory / f"{stem}.{extension}"
    if path.is_symlink() or path.resolve().parent != directory.resolve():
        raise SystemExit(f"ERROR: Unsafe output path: {path}")
    return path
