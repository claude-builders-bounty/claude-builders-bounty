"""
Auto CHANGELOG Generator
-----------------------
Tự động sinh CHANGELOG có cấu trúc từ lịch sử git commits.
Hỗ trợ quy ước commit message (Conventional Commits) và xuất Markdown.

Bounty: [BOUNTY $50] Generate a structured CHANGELOG from git history
Repo: https://github.com/claude-builders-bounty/claude-builders-bounty
"""

from __future__ import annotations

import re
import subprocess
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional

# Mapping loại commit -> tiêu đề nhóm trong CHANGELOG
TYPE_MAP = {
    "feat": "Tính năng mới",
    "fix": "Sửa lỗi",
    "docs": "Tài liệu",
    "style": "Định dạng code",
    "refactor": "Refactor",
    "perf": "Hiệu năng",
    "test": "Test",
    "build": "Build",
    "ci": "CI/CD",
    "chore": "Khác",
}

# Regex parse Conventional Commits: type(scope)!: description
COMMIT_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]+)\))?(?P<break>!)?:\s*(?P<desc>.+)$",
    re.IGNORECASE,
)


def run_git(args: List[str], cwd: Optional[Path] = None) -> str:
    """Chạy lệnh git và trả về stdout."""
    result = subprocess.run(
        ["git"] + args,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def get_commits(
    cwd: Path,
    since: Optional[str] = None,
    until: Optional[str] = None,
    max_count: Optional[int] = None,
) -> List[dict]:
    """Lấy danh sách commit từ repo git."""
    args: List[str] = [
        "log",
        "--pretty=format:%H%x09%an%x09%ad%x09%s",
        "--date=short",
    ]
    if since:
        args += [f"--since={since}"]
    if until:
        args += [f"--until={until}"]
    if max_count:
        args += [f"-n={max_count}"]

    output = run_git(args, cwd=cwd)
    commits: List[dict] = []
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        sha, author, date, subject = parts[0], parts[1], parts[2], "\t".join(parts[3:])
        commits.append(
            {
                "sha": sha,
                "author": author,
                "date": date,
                "subject": subject,
                "parsed": parse_commit(subject),
            }
        )
    return commits


def parse_commit(subject: str) -> dict:
    """Phân tích một commit message theo Conventional Commits."""
    m = COMMIT_RE.match(subject.strip())
    if not m:
        return {
            "type": "other",
            "scope": None,
            "break": False,
            "desc": subject,
            "is_conventional": False,
        }
    return {
        "type": m.group("type").lower(),
        "scope": m.group("scope"),
        "break": bool(m.group("break")),
        "desc": m.group("desc"),
        "is_conventional": True,
    }


def group_commits(commits: Iterable[dict]) -> OrderedDict:
    """Nhóm commit theo loại và mức độ breaking change."""
    groups: OrderedDict[str, List[dict]] = OrderedDict()

    # Nhóm breaking changes trước
    breaking: List[dict] = []
    others: List[dict] = []

    for c in commits:
        p = c["parsed"]
        if p["break"]:
            breaking.append(c)
        else:
            others.append(c)

    if breaking:
        groups["💥 Breaking Changes"] = breaking

    for c in others:
        p = c["parsed"]
        label = TYPE_MAP.get(p["type"], "Khác")
        groups.setdefault(label, []).append(c)

    return groups


def format_entry(c: dict) -> str:
    """Định dạng một dòng entry trong CHANGELOG."""
    p = c["parsed"]
    scope = f"({p['scope']}) " if p["scope"] else ""
    prefix = "💥 " if p["break"] else ""
    return f"- {prefix}{p['type']}{scope}{p['desc']} (`{c['sha'][:7]}`)"


def generate_markdown(
    groups: OrderedDict,
    repo_name: str = "Repository",
    version: Optional[str] = None,
) -> str:
    """Sinh nội dung CHANGELOG Markdown."""
    lines: List[str] = []
    title_version = f" {version}" if version else ""
    date_str = datetime.now().strftime("%Y-%m-%d")
    lines.append(f"# Changelog{title_version}")
    lines.append("")
    lines.append(f"Tất cả các thay đổi đáng chú ý cho dự án **{repo_name}** sẽ được ghi lại trong file này.")
    lines.append("")
    lines.append(f"## [{version or 'Unreleased'}] - {date_str}")
    lines.append("")

    if not groups:
        lines.append("* Không có thay đổi nào trong khoảng thời gian này.*")
        lines.append("")
        return "\n".join(lines)

    for group_name, items in groups.items():
        lines.append(f"### {group_name}")
        lines.append("")
        for c in items:
            lines.append(format_entry(c))
        lines.append("")

    return "\n".join(lines)


def write_changelog(
    cwd: Path,
    output_path: Path = Path("CHANGELOG.md"),
    repo_name: str = "Repository",
    version: Optional[str] = None,
    since: Optional[str] = None,
    until: Optional[str] = None,
    max_count: Optional[int] = None,
) -> Path:
    """Toàn bộ quy trình: lấy commit -> nhóm -> sinh Markdown -> ghi file."""
    commits = get_commits(cwd=cwd, since=since, until=until, max_count=max_count)
    groups = group_commits(commits)
    md = generate_markdown(groups=groups, repo_name=repo_name, version=version)
    output_path.write_text(md, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Tự động sinh CHANGELOG từ git history")
    parser.add_argument("--repo", default=".", help="Đường dẫn repo git (mặc định: thư mục hiện tại)")
    parser.add_argument("--output", default="CHANGELOG.md", help="File xuất ra (mặc định: CHANGELOG.md)")
    parser.add_argument("--version", default=None, help="Phiên bản (mặc định: Unreleased)")
    parser.add_argument("--since", default=None, help="Lấy commit từ ngày (YYYY-MM-DD)")
    parser.add_argument("--until", default=None, help="Lấy commit đến ngày (YYYY-MM-DD)")
    parser.add_argument("--max-count", type=int, default=None, help="Giới hạn số commit")
    args = parser.parse_args()

    repo_path = Path(args.repo).resolve()
    out_path = Path(args.output)
    written = write_changelog(
        cwd=repo_path,
        output_path=out_path,
        repo_name=repo_path.name,
        version=args.version,
        since=args.since,
        until=args.until,
        max_count=args.max_count,
    )
    print(f"✅ Đã ghi CHANGELOG vào: {written}")
