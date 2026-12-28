"""Unit and integration tests for scripts/sync_skills.py."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_skills


def make_memory_source(files: dict[str, str]):
    return sync_skills.MemorySource(files)


class SyncSkillsSlice1Tests(unittest.TestCase):
    def test_syncs_skill_with_readme_summary_openai_meta_and_stripped_h1(self):
        source = make_memory_source(
            {
                "README.md": (
                    "# Agent Skills\n\n"
                    "| 领域 | 技能 | 用途 |\n"
                    "| --- | --- | --- |\n"
                    "| 设计 | [yy-design](skills/design/yy-design/SKILL.md) | 制作和评审交互原型、幻灯片与信息图 |\n"
                    "| 写作 | [notion-to-blog](skills/writing/notion-to-blog/SKILL.md) | 将 Notion 页面转换为带图片的 Jekyll 文章 |\n"
                ),
                "skills/design/yy-design/SKILL.md": (
                    "---\n"
                    "name: yy-design\n"
                    "description: Create high-fidelity prototypes and slides.\n"
                    "---\n\n"
                    "# YY Design\n\n"
                    "## 何时使用\n\n"
                    "制作原型与演示文稿。\n"
                ),
                "skills/design/yy-design/agents/openai.yaml": (
                    'interface:\n'
                    '  display_name: "YY Design"\n'
                    '  short_description: "创建高保真 HTML 设计原型"\n'
                    '  default_prompt: "使用 $yy-design 创建设计原型。"\n'
                ),
                "skills/design/yy-design/references/yy-vi-v2.md": "# VI\n",
                "skills/design/yy-design/scripts/render.mjs": "// script\n",
                "skills/writing/notion-to-blog/SKILL.md": (
                    "---\n"
                    "name: notion-to-blog\n"
                    "description: >-\n"
                    "  将 Notion 页面自动转化为 Jekyll 博客文章并推送。\n"
                    "  当用户给出 Notion URL 时使用。\n"
                    "---\n\n"
                    "# Notion → Jekyll\n\n"
                    "## 工作流\n\n"
                    "运行 convert.py。\n"
                ),
                "skills/writing/LICENSE": "MIT License\n",
            }
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "_skills"
            report = sync_skills.sync_skills(source, out_dir)

            self.assertEqual(report.synced, ["notion-to-blog", "yy-design"])
            self.assertEqual(report.removed, [])

            yy_text = (out_dir / "yy-design.md").read_text(encoding="utf-8")
            self.assertIn('layout: skill', yy_text)
            self.assertIn('title: "yy-design"', yy_text)
            self.assertIn('display_name: "YY Design"', yy_text)
            self.assertIn('domain: "design"', yy_text)
            self.assertIn('domain_label: "设计"', yy_text)
            self.assertIn('sort_key: "02-yy-design"', yy_text)
            self.assertIn('summary: "制作和评审交互原型、幻灯片与信息图"', yy_text)
            self.assertIn('install_cmd: "npx skills add wangyiyang/skills --skill yy-design"', yy_text)
            self.assertIn('default_prompt: "使用 $yy-design 创建设计原型。"', yy_text)
            self.assertIn('permalink: /skills/yy-design/', yy_text)
            self.assertIn('source_url: "https://github.com/wangyiyang/skills/tree/main/skills/design/yy-design"', yy_text)
            self.assertNotIn("\n# YY Design\n", yy_text)
            self.assertIn("## 何时使用", yy_text)
            self.assertIn('"references/"', yy_text)
            self.assertIn('"scripts/"', yy_text)

            notion_text = (out_dir / "notion-to-blog.md").read_text(encoding="utf-8")
            self.assertIn('description: "将 Notion 页面自动转化为 Jekyll 博客文章并推送。 当用户给出 Notion URL 时使用。"', notion_text)
            self.assertIn('license_label: "MIT"', notion_text)


class SyncSkillsSlice2Tests(unittest.TestCase):
    def test_rewrites_relative_links_and_escapes_liquid_without_touching_code_fences(self):
        source = make_memory_source(
            {
                "skills/dev/demo-skill/SKILL.md": (
                    "---\n"
                    "name: demo-skill\n"
                    "description: Demo skill for links and liquid.\n"
                    "---\n\n"
                    "# Demo Skill\n\n"
                    "读 [规范](references/guide.md#rules) 和 [脚本目录](scripts/) 以及 [上级](../LICENSE)。\n"
                    "保留 [外链](https://example.com/a) 和 [锚点](#usage)。\n\n"
                    "模板变量示例：`{{ user_name }}` 与 `{% if ok %}`。\n\n"
                    "```markdown\n"
                    "[代码里的相对链接不应改写](references/guide.md)\n"
                    "echo {{ raw_var }}\n"
                    "```\n"
                ),
                "skills/dev/demo-skill/references/guide.md": "# Guide\n",
                "skills/dev/demo-skill/scripts/run.py": "print('hi')\n",
                "skills/dev/LICENSE": "License\n",
            }
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "_skills"
            sync_skills.sync_skills(source, out_dir)
            rendered = (out_dir / "demo-skill.md").read_text(encoding="utf-8")

            self.assertIn(
                "[规范](https://github.com/wangyiyang/skills/blob/main/skills/dev/demo-skill/references/guide.md#rules)",
                rendered,
            )
            self.assertIn(
                "[脚本目录](https://github.com/wangyiyang/skills/tree/main/skills/dev/demo-skill/scripts)",
                rendered,
            )
            self.assertIn(
                "[上级](https://github.com/wangyiyang/skills/blob/main/skills/dev/LICENSE)",
                rendered,
            )
            self.assertIn("[外链](https://example.com/a)", rendered)
            self.assertIn("[锚点](#usage)", rendered)
            self.assertIn("[代码里的相对链接不应改写](references/guide.md)", rendered)
            self.assertIn("{% raw %}{{{% endraw %} user_name {% raw %}}}{% endraw %}", rendered)
            self.assertIn("{% raw %}{%{% endraw %} if ok {% raw %}%}{% endraw %}", rendered)
            self.assertIn("echo {% raw %}{{{% endraw %} raw_var {% raw %}}}{% endraw %}", rendered)


class SyncSkillsSlice3Tests(unittest.TestCase):
    def test_applies_overlay_exclude_note_related_posts_and_cleans_stale_files(self):
        source = make_memory_source(
            {
                "skills/dev/keep-skill/SKILL.md": (
                    "---\nname: keep-skill\ndescription: Keep me.\n---\n\n## Usage\nRun it.\n"
                ),
                "skills/dev/hide-skill/SKILL.md": (
                    "---\nname: hide-skill\ndescription: Hide me.\n---\n\n## Usage\nHidden.\n"
                ),
            }
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "_skills"
            out_dir.mkdir()
            (out_dir / "old-removed.md").write_text("stale", encoding="utf-8")
            (out_dir / "hide-skill.md").write_text("stale hidden", encoding="utf-8")

            overlay = tmp_path / "agent_skills.yml"
            overlay.write_text(
                (
                    "exclude:\n"
                    "  - hide-skill\n"
                    "skills:\n"
                    "  keep-skill:\n"
                    '    note: "来自博客实践的补充导读。"\n'
                    "    related_posts:\n"
                    '      - title: "Skill 的第一性原理"\n'
                    '        url: "/2026/04/09/skill-first-principles/"\n'
                ),
                encoding="utf-8",
            )

            report = sync_skills.sync_skills(source, out_dir, overlay_path=overlay)

            self.assertEqual(report.synced, ["keep-skill"])
            self.assertEqual(report.skipped, ["hide-skill"])
            self.assertEqual(report.removed, ["hide-skill", "old-removed"])
            self.assertFalse((out_dir / "old-removed.md").exists())
            self.assertFalse((out_dir / "hide-skill.md").exists())

            rendered = (out_dir / "keep-skill.md").read_text(encoding="utf-8")
            self.assertIn('note: "来自博客实践的补充导读。"', rendered)
            self.assertIn('title: "Skill 的第一性原理"', rendered)
            self.assertIn('url: "/2026/04/09/skill-first-principles/"', rendered)


class SyncSkillsSlice4Tests(unittest.TestCase):
    def test_adds_fin_disclaimer_and_package_url_when_present(self):
        source = make_memory_source(
            {
                "skills/fin/asymmetric-grid-strategy/SKILL.md": (
                    "---\nname: asymmetric-grid-strategy\n"
                    "description: |\n"
                    "  计算非对称网格交易信号。\n"
                    "  支持生成完整策略手册。\n"
                    "---\n\n## 用途\n计算买卖份数。\n"
                ),
                "packages/asymmetric-grid-strategy.skill": "binary-placeholder",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "_skills"
            sync_skills.sync_skills(source, out_dir)
            rendered = (out_dir / "asymmetric-grid-strategy.md").read_text(encoding="utf-8")
            self.assertIn("仅供研究参考，不构成任何投资建议", rendered)
            self.assertIn(
                'package_url: "https://github.com/wangyiyang/skills/blob/main/packages/asymmetric-grid-strategy.skill"',
                rendered,
            )

    def test_raises_explicit_error_on_invalid_frontmatter_or_name_mismatch_or_duplicates(self):
        bad_frontmatter = make_memory_source({"skills/dev/broken/SKILL.md": "# No frontmatter\n"})
        name_mismatch = make_memory_source(
            {"skills/dev/folder-a/SKILL.md": "---\nname: other-name\ndescription: x\n---\nBody\n"}
        )
        duplicate_name = make_memory_source(
            {
                "skills/dev/same/SKILL.md": "---\nname: same\ndescription: a\n---\nA\n",
                "skills/writing/same/SKILL.md": "---\nname: same\ndescription: b\n---\nB\n",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "_skills"
            for bad_source in (bad_frontmatter, name_mismatch, duplicate_name):
                with self.subTest(files=bad_source.list_files()):
                    with self.assertRaises(sync_skills.SyncError):
                        sync_skills.sync_skills(bad_source, out_dir)


class GitRefSourceIntegrationTests(unittest.TestCase):
    def _git(self, repo: Path, *args: str) -> None:
        subprocess.run(
            ["git", *args],
            cwd=repo,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_reads_specified_git_ref_and_ignores_other_branch_and_dirty_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "skills"
            repo.mkdir()
            self._git(repo, "init", "-b", "main")
            self._git(repo, "config", "user.email", "test@example.com")
            self._git(repo, "config", "user.name", "Tester")

            main_skill = repo / "skills" / "dev" / "alpha" / "SKILL.md"
            main_skill.parent.mkdir(parents=True)
            main_skill.write_text("---\nname: alpha\ndescription: Alpha.\n---\nBody\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "add alpha")

            self._git(repo, "checkout", "-b", "feat/beta")
            beta_skill = repo / "skills" / "design" / "beta" / "SKILL.md"
            beta_skill.parent.mkdir(parents=True)
            beta_skill.write_text("---\nname: beta\ndescription: Beta.\n---\nBeta body\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "add beta")

            dirty_skill = repo / "skills" / "writing" / "dirty" / "SKILL.md"
            dirty_skill.parent.mkdir(parents=True)
            dirty_skill.write_text("---\nname: dirty\ndescription: Dirty.\n---\nDirty\n", encoding="utf-8")

            out_main = root / "_skills_main"
            rc = sync_skills.main(["--source", str(repo), "--ref", "main", "--output", str(out_main)])
            self.assertEqual(rc, 0)
            self.assertEqual([p.stem for p in out_main.glob("*.md")], ["alpha"])

            out_beta = root / "_skills_beta"
            rc_beta = sync_skills.main(["--source", str(repo), "--ref", "feat/beta", "--output", str(out_beta)])
            self.assertEqual(rc_beta, 0)
            self.assertEqual(sorted(p.stem for p in out_beta.glob("*.md")), ["alpha", "beta"])

    def test_raises_sync_error_for_missing_repo_or_unknown_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(sync_skills.SyncError):
                sync_skills.GitRefSource(root / "does-not-exist", "main").list_files()

            repo = root / "empty-repo"
            repo.mkdir()
            self._git(repo, "init", "-b", "main")
            with self.assertRaises(sync_skills.SyncError):
                sync_skills.GitRefSource(repo, "nonexistent-ref").list_files()


if __name__ == "__main__":
    unittest.main()
