"""YAML parsing, Markdown link/Liquid transforms, and Jekyll rendering for skills."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import posixpath
import re


FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)
MD_LINK_RE = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LIQUID_TOKEN_RE = re.compile(r"(\{\{|\}\}|\{%|%\})")


@dataclass
class OverlayConfig:
    exclude: set[str] = field(default_factory=set)
    skills: dict[str, dict[str, object]] = field(default_factory=dict)


def unquote_yaml_scalar(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return json.loads(value)
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def parse_simple_yaml(text: str) -> dict[str, object]:
    """Parse flat or single-nested YAML mappings with block scalar support."""
    result: dict[str, object] = {}
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        if len(line) - len(line.lstrip(" ")) > 0 or ":" not in stripped:
            idx += 1
            continue
        key, rest = stripped.split(":", 1)
        key, rest = key.strip(), rest.strip()
        if rest in ("|", "|-", ">", ">-"):
            idx, result[key] = _consume_block_scalar(lines, idx + 1, rest)
        elif rest == "":
            idx, result[key] = _consume_nested_map(lines, idx + 1)
        else:
            result[key] = unquote_yaml_scalar(rest)
            idx += 1
    return result


def _consume_block_scalar(lines: list[str], start: int, style: str) -> tuple[int, str]:
    collected: list[str] = []
    idx = start
    while idx < len(lines):
        line = lines[idx]
        if line.strip() and not line.startswith(" "):
            break
        collected.append(line.strip())
        idx += 1
    while collected and collected[-1] == "":
        collected.pop()
    if style.startswith(">"):
        return idx, " ".join(part for part in collected if part)
    return idx, "\n".join(collected)


def _consume_nested_map(lines: list[str], start: int) -> tuple[int, dict[str, str]]:
    nested: dict[str, str] = {}
    idx = start
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        if not line.startswith(" "):
            break
        if ":" in stripped:
            sub_key, sub_val = stripped.split(":", 1)
            nested[sub_key.strip()] = unquote_yaml_scalar(sub_val)
        idx += 1
    return idx, nested


def split_frontmatter(text: str, rel_path: str, error_cls: type[Exception]) -> tuple[dict[str, object], str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise error_cls(f"Missing or invalid YAML frontmatter in {rel_path}")
    return parse_simple_yaml(match.group(1)), text[match.end():]


def load_overlay(overlay_path: Path | None) -> OverlayConfig:
    if overlay_path is None or not overlay_path.exists():
        return OverlayConfig()
    config = OverlayConfig()
    section, current_skill, in_related = "", "", False
    for raw_line in overlay_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent == 0:
            section = stripped.split(":", 1)[0].strip()
            current_skill, in_related = "", False
            continue
        if section == "exclude" and stripped.startswith("- "):
            config.exclude.add(unquote_yaml_scalar(stripped[2:]))
        elif section == "skills":
            current_skill, in_related = _parse_overlay_skill_line(
                config.skills, indent, stripped, current_skill, in_related
            )
    return config


def _parse_overlay_skill_line(
    skills_map: dict[str, dict[str, object]],
    indent: int,
    stripped: str,
    current_skill: str,
    in_related: bool,
) -> tuple[str, bool]:
    if indent == 2 and stripped.endswith(":"):
        name = stripped[:-1].strip()
        skills_map.setdefault(name, {"note": "", "related_posts": []})
        return name, False
    if not current_skill:
        return current_skill, in_related
    entry = skills_map[current_skill]
    if indent == 4 and stripped.startswith("note:"):
        entry["note"] = unquote_yaml_scalar(stripped.split(":", 1)[1])
        return current_skill, False
    if indent == 4 and stripped.startswith("related_posts:"):
        return current_skill, True
    if in_related and stripped.startswith("- "):
        key, val = stripped[2:].split(":", 1)
        entry["related_posts"].append({key.strip(): unquote_yaml_scalar(val)})
    elif in_related and ":" in stripped and entry["related_posts"]:
        key, val = stripped.split(":", 1)
        entry["related_posts"][-1][key.strip()] = unquote_yaml_scalar(val)
    return current_skill, in_related


def strip_leading_h1(body: str) -> str:
    lines = body.lstrip("\r\n").splitlines()
    if lines and re.match(r"^#\s+\S", lines[0]):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    return "\n".join(lines).strip() + "\n"


def _collect_known_dirs(all_files: set[str]) -> set[str]:
    dirs: set[str] = set()
    for rel in all_files:
        parts = rel.split("/")[:-1]
        for idx in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:idx]))
    return dirs


def rewrite_relative_links(
    body: str, skill_dir: str, all_files: set[str], repo_slug: str, ref: str
) -> str:
    known_dirs = _collect_known_dirs(all_files)
    out_lines: list[str] = []
    in_fence, fence_char = False, ""

    def replace_link(match: re.Match[str]) -> str:
        prefix, target, suffix = match.group(1), match.group(2), match.group(3)
        if re.match(r"^(?:https?:|mailto:|/|#)", target):
            return match.group(0)
        path_part, sep, frag = target.partition("#")
        normalized = posixpath.normpath(posixpath.join(skill_dir, path_part))
        if normalized.startswith(".."):
            return match.group(0)
        is_dir = path_part.endswith("/") or (normalized in known_dirs and normalized not in all_files)
        kind = "tree" if is_dir else "blob"
        url = f"https://github.com/{repo_slug}/{kind}/{ref}/{normalized}"
        return f"{prefix}{url}#{frag}{suffix}" if sep else f"{prefix}{url}{suffix}"

    for line in body.splitlines():
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)[0]
            if not in_fence:
                in_fence, fence_char = True, marker
            elif marker == fence_char:
                in_fence, fence_char = False, ""
            out_lines.append(line)
            continue
        out_lines.append(line if in_fence else MD_LINK_RE.sub(replace_link, line))
    return "\n".join(out_lines) + "\n"


def escape_liquid(body: str) -> str:
    return LIQUID_TOKEN_RE.sub(r"{% raw %}\1{% endraw %}", body)


def render_skill_markdown(frontmatter: dict[str, object], body: str) -> str:
    lines = ["---"]
    for key, value in frontmatter.items():
        lines.extend(_format_yaml_entry(key, value))
    lines.extend(["---", ""])
    return "\n".join(lines) + body


def _format_yaml_entry(key: str, value: object) -> list[str]:
    if isinstance(value, bool):
        return [f"{key}: {'true' if value else 'false'}"]
    if isinstance(value, int):
        return [f"{key}: {value}"]
    if isinstance(value, list):
        if not value:
            return [f"{key}: []"]
        out = [f"{key}:"]
        for item in value:
            if isinstance(item, dict):
                for idx, (sub_k, sub_v) in enumerate(item.items()):
                    prefix = "  - " if idx == 0 else "    "
                    out.append(f"{prefix}{sub_k}: {json.dumps(str(sub_v), ensure_ascii=False)}")
            else:
                out.append(f"  - {json.dumps(str(item), ensure_ascii=False)}")
        return out
    if key in ("layout", "permalink"):
        return [f"{key}: {value}"]
    return [f"{key}: {json.dumps(str(value), ensure_ascii=False)}"]
