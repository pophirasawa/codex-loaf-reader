from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path


CONTENT_PATTERNS = (
    (
        "Windows user-profile path",
        re.compile(r"(?i)\b[A-Z]:[\\/]+Users[\\/]+[^<>{}\s'\"\\/]+"),
    ),
    (
        "POSIX user-profile path",
        re.compile(r"(?i)(?<![A-Za-z0-9])/(?:Users|home)/[^<>{}\s'\"/]+"),
    ),
    (
        "email address",
        re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    ),
    (
        "private key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
    (
        "OpenAI-style secret key",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    ),
    (
        "GitHub access token",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    ),
)

TEXT_EXTENSIONS = {
    ".css",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".jsonl",
    ".md",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a repository for common public-release privacy leaks")
    parser.add_argument("--history", action="store_true", help="Also check commit author emails")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    issues = scan_repository(root)
    if args.history:
        issues.extend(scan_history(root))
    if issues:
        for issue in issues:
            print(f"ERROR: {issue}", file=sys.stderr)
        return 1
    print("Public-release privacy check passed.")
    return 0


def scan_repository(root: Path) -> list[str]:
    issues: list[str] = []
    for relative_path in repository_files(root):
        path = root / relative_path
        if not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {"LICENSE"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        issues.extend(scan_text(relative_path, text))
    return issues


def repository_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return [Path(item) for item in result.stdout.decode("utf-8").split("\0") if item]


def scan_text(path: Path, text: str) -> list[str]:
    issues: list[str] = []
    for label, pattern in CONTENT_PATTERNS:
        match = pattern.search(text)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            issues.append(f"{path}:{line}: found {label}")
    return issues


def scan_history(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "log", "--all", "--format=%ae"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    issues: list[str] = []
    for email in sorted(set(result.stdout.splitlines())):
        normalized = email.strip().lower()
        if normalized and not normalized.endswith("@users.noreply.github.com"):
            issues.append("Git history contains a non-noreply author email")
            break
    return issues


if __name__ == "__main__":
    raise SystemExit(main())
