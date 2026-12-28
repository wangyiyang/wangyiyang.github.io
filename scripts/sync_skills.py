#!/usr/bin/env python3
"""Sync public Agent Skills from wangyiyang/skills into Jekyll _skills/ collection."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess
import sys
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skill_markdown as sm


DOMAIN_META: dict[str, tuple[str, int]] = {
    "dev": ("开发", 1),
    "design": ("设计", 2),
    "writing": ("写作", 3),
    "fin": ("金融", 4),
}

README_ROW_RE = re.compile(
    r"^\|\s*[^|]+\|\s*\[([^\]]+)\]\((skills/[^)]+/SKILL\.md)\)\s*\|\s*([^|]+?)\s*\|$"
)
BUNDLED_CANDIDATES = (
    "README.md",
    "scripts",
    "references",
    "assets",
    "templates",
    "config",
    "data",
    "evals",
)
FIN_DISCLAIMER = "本技能及配套评测资料仅供研究参考，不构成任何投资建议。"


class SyncError(RuntimeError):
    """Explicit error raised when skill synchronization fails."""


class SkillSource(Protocol):
    def list_files(self) -> list[str]: ...
    def read_text(self, rel_path: str) -> str: ...


@dataclass
class MemorySource:
    files: dict[str, str]

    def list_files(self) -> list[str]:
        return sorted(self.files.keys())

    def read_text(self, rel_path: str) -> str:
        if rel_path not in self.files:
            raise FileNotFoundError(rel_path)
        return self.files[rel_path]


@dataclass
class GitRefSource:
    repo_dir: Path
    ref: str = "main"

    def _run_git(self, *args: str) -> str:
        if not self.repo_dir.is_dir():
            raise SyncError(f"Skills repository not found: {self.repo_dir}")
        proc = subprocess.run(
            ["git", *args],
            cwd=self.repo_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if proc.returncode != 0:
            raise SyncError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout

    def list_files(self) -> list[str]:
        self._run_git("rev-parse", "--verify", f"{self.ref}^{{commit}}")
        output = self._run_git("ls-tree", "-r", "--name-only", "-z", self.ref)
        return sorted(path for path in output.split("\0") if path)

    def read_text(self, rel_path: str) -> str:
        return self._run_git("show", f"{self.ref}:{rel_path}")


@dataclass
class SyncReport:
    synced: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _parse_readme_summaries(source: SkillSource, all_files: set[str]) -> dict[str, str]:
    if "README.md" not in all_files:
        return {}
    summaries: dict[str, str] = {}
    for line in source.read_text("README.md").splitlines():
        match = README_ROW_RE.match(line.strip())
        if match:
            summaries[match.group(1).strip()] = match.group(3).strip()
    return summaries


def _collect_bundled_items(prefix: str, all_files: list[str]) -> list[str]:
    found: set[str] = set()
    for rel in all_files:
        if not rel.startswith(prefix):
            continue
        rest = rel[len(prefix):]
        top = rest.split("/", 1)[0]
        if top == "README.md":
            found.add("README.md")
        elif "/" in rest and top in BUNDLED_CANDIDATES:
            found.add(f"{top}/")
    return sorted(found)


def _load_openai_interface(
    source: SkillSource, all_files_set: set[str], domain: str, name: str
) -> dict[str, str]:
    openai_path = f"skills/{domain}/{name}/agents/openai.yaml"
    if openai_path not in all_files_set:
        return {}
    parsed = sm.parse_simple_yaml(source.read_text(openai_path))
    iface = parsed.get("interface")
    return iface if isinstance(iface, dict) else {}


def _build_frontmatter(
    domain: str,
    name: str,
    skill_path: str,
    description: str,
    summary: str,
    openai_iface: dict[str, str],
    all_files: list[str],
    all_files_set: set[str],
    overlay_entry: dict[str, object],
    repo_slug: str,
    ref: str,
) -> dict[str, object]:
    domain_label, domain_order = DOMAIN_META.get(domain, (domain, 99))
    package_rel = f"packages/{name}.skill"
    is_writing = domain == "writing"
    return {
        "layout": "skill",
        "title": name,
        "skill_name": name,
        "display_name": openai_iface.get("display_name", "").strip() or name,
        "domain": domain,
        "domain_label": domain_label,
        "domain_order": domain_order,
        "sort_key": f"{domain_order:02d}-{name}",
        "summary": summary,
        "description": description or summary,
        "keywords": f"{name}, {domain_label}, Agent Skill, {repo_slug}",
        "install_cmd": f"npx skills add {repo_slug} --skill {name}",
        "default_prompt": openai_iface.get("default_prompt", "").strip(),
        "source_url": f"https://github.com/{repo_slug}/tree/{ref}/skills/{domain}/{name}",
        "skill_md_url": f"https://github.com/{repo_slug}/blob/{ref}/{skill_path}",
        "repo_slug": repo_slug,
        "source_ref": ref,
        "license_label": "MIT" if is_writing else "源码公开，未另行授予统一许可",
        "license_url": f"https://github.com/{repo_slug}/blob/{ref}/skills/writing/LICENSE" if is_writing else "",
        "disclaimer": FIN_DISCLAIMER if domain == "fin" else "",
        "package_url": f"https://github.com/{repo_slug}/blob/{ref}/{package_rel}" if package_rel in all_files_set else "",
        "bundled_items": _collect_bundled_items(f"skills/{domain}/{name}/", all_files),
        "note": str(overlay_entry.get("note", "")),
        "related_posts": overlay_entry.get("related_posts", []),
        "menu": "技能",
        "comments": True,
        "permalink": f"/skills/{name}/",
    }


def _build_skill_document(
    skill_path: str,
    source: SkillSource,
    all_files: list[str],
    all_files_set: set[str],
    readme_summaries: dict[str, str],
    overlay: sm.OverlayConfig,
    repo_slug: str,
    ref: str,
) -> str:
    _, domain, name, _ = skill_path.split("/")
    meta, raw_body = sm.split_frontmatter(source.read_text(skill_path), skill_path, SyncError)
    declared_name = str(meta.get("name", "")).strip()
    if declared_name != name:
        raise SyncError(
            f"Skill frontmatter name '{declared_name}' does not match directory '{name}' in {skill_path}"
        )
    description = str(meta.get("description", "")).strip()
    openai_iface = _load_openai_interface(source, all_files_set, domain, name)
    summary = (
        readme_summaries.get(name)
        or openai_iface.get("short_description", "").strip()
        or description
    )
    frontmatter = _build_frontmatter(
        domain,
        name,
        skill_path,
        description,
        summary,
        openai_iface,
        all_files,
        all_files_set,
        overlay.skills.get(name, {}),
        repo_slug,
        ref,
    )
    body = sm.escape_liquid(
        sm.rewrite_relative_links(
            sm.strip_leading_h1(raw_body), f"skills/{domain}/{name}", all_files_set, repo_slug, ref
        )
    )
    return sm.render_skill_markdown(frontmatter, body)


def _cleanup_stale_files(output_dir: Path, keep_names: set[str]) -> list[str]:
    removed: list[str] = []
    for existing in sorted(output_dir.glob("*.md")):
        if existing.stem not in keep_names:
            existing.unlink()
            removed.append(existing.stem)
    return removed


def sync_skills(
    source: SkillSource,
    output_dir: Path,
    *,
    overlay_path: Path | None = None,
    repo_slug: str = "wangyiyang/skills",
    ref: str = "main",
) -> SyncReport:
    overlay = sm.load_overlay(overlay_path)
    all_files = source.list_files()
    all_files_set = set(all_files)
    readme_summaries = _parse_readme_summaries(source, all_files_set)
    skill_entries = sorted(
        f for f in all_files if re.fullmatch(r"skills/[^/]+/[^/]+/SKILL\.md", f)
    )

    seen_names: set[str] = set()
    rendered_docs: dict[str, str] = {}
    report = SyncReport()
    for skill_path in skill_entries:
        name = skill_path.split("/")[2]
        if name in seen_names:
            raise SyncError(f"Duplicate skill name detected across domains: {name}")
        seen_names.add(name)
        if name in overlay.exclude:
            report.skipped.append(name)
            continue
        rendered_docs[name] = _build_skill_document(
            skill_path, source, all_files, all_files_set, readme_summaries, overlay, repo_slug, ref
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    for name, content in rendered_docs.items():
        (output_dir / f"{name}.md").write_text(content, encoding="utf-8")
        report.synced.append(name)

    report.synced.sort()
    report.skipped.sort()
    report.removed = _cleanup_stale_files(output_dir, set(report.synced))
    return report


def _build_arg_parser(blog_root: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync public Agent Skills from a git ref into Jekyll _skills/."
    )
    parser.add_argument("--source", type=Path, default=blog_root.parent / "skills")
    parser.add_argument("--ref", default="main")
    parser.add_argument("--output", type=Path, default=blog_root / "_skills")
    parser.add_argument("--overlay", type=Path, default=blog_root / "_data" / "agent_skills.yml")
    parser.add_argument("--repo", default="wangyiyang/skills")
    return parser


def main(argv: list[str] | None = None) -> int:
    blog_root = Path(__file__).resolve().parents[1]
    args = _build_arg_parser(blog_root).parse_args(argv)
    try:
        report = sync_skills(
            GitRefSource(args.source.resolve(), args.ref),
            args.output,
            overlay_path=args.overlay,
            repo_slug=args.repo,
            ref=args.ref,
        )
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Synced {len(report.synced)} skills from {args.repo}@{args.ref} -> {args.output}"
        f" (skipped={len(report.skipped)}, removed={len(report.removed)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
