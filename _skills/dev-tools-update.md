---
layout: skill
title: "dev-tools-update"
skill_name: "dev-tools-update"
display_name: "dev-tools-update"
domain: "dev"
domain_label: "开发"
domain_order: 1
sort_key: "01-dev-tools-update"
summary: "预览开发工具更新，确认后按配置执行"
description: "更新本机开发工具、检查更新脚本或配置按机器执行的开发工具定时任务时使用。"
keywords: "dev-tools-update, 开发, Agent Skill, wangyiyang/skills"
install_cmd: "npx skills add wangyiyang/skills --skill dev-tools-update"
default_prompt: ""
source_url: "https://github.com/wangyiyang/skills/tree/main/skills/dev/dev-tools-update"
skill_md_url: "https://github.com/wangyiyang/skills/blob/main/skills/dev/dev-tools-update/SKILL.md"
repo_slug: "wangyiyang/skills"
source_ref: "main"
license_label: "源码公开，未另行授予统一许可"
license_url: ""
disclaimer: ""
package_url: ""
bundled_items:
  - "assets/"
  - "references/"
  - "scripts/"
note: ""
related_posts: []
menu: "技能"
comments: true
permalink: /skills/dev-tools-update/
---
脚本可脱离 Agent 独立运行；仓库只保存更新逻辑，机器配置、凭据、日志和定时任务留在本机。

## 工作流

1. 查看 `scripts/dev_tools_update.py --help`，确认目标工具的安装方式、当前路径和权限。`ntn` 自动更新仅支持官方安装脚本版 `~/.local/bin/ntn` 普通文件；其他位置或包管理器安装应使用其对应的更新方式。Codex 需要 Homebrew cask，Claude 使用自己的 `update`。
2. 默认一次处理一个指定工具：`python3 scripts/dev_tools_update.py --tool grok` 只显示计划。只有用户要求执行更新时才加 `--apply`；批量必须显式使用 `--all`，并通过本机配置的 `enabled` 列表限制范围。不能以安装 skill 代替用户同意运行升级或创建定时任务。
3. 脚本输出每项命令和结果，部分失败继续处理但整体非零。`ntn` 额外检查实际版本；其他工具的 `COMPLETED` 仅代表命令退出码为零，不能声称版本已变化。目标不可执行或配置不正确时停止并说明，不自动安装缺失工具。
4. 需要定时运行时，先展示本机配置和计划，明确时间、日志与通知，再使用目标系统已有的调度器；每台机器独立配置。Hermes 脚本任务有脚本目录和运行环境约束，以目标版本文档为准。先验证离线模拟，不直接改动现有定时任务或覆盖它。
5. 仓库是公开的，不提交配置中的私密路径、凭据、日志或系统快照；不要自动从 GitHub 拉取未经确认的最新代码后立即执行。

## 单独使用

无需安装 Skill、无需 Hermes：Python 3.9+ 在 macOS / Linux 上运行脚本。完整用法和配置见 [独立脚本说明](https://github.com/wangyiyang/skills/blob/main/skills/dev/dev-tools-update/references/standalone.md)。脚本只使用 Python 标准库；`ntn` 更新还需要系统 `curl`。

```bash
python3 scripts/dev_tools_update.py --tool grok             # 仅预览
python3 scripts/dev_tools_update.py --tool grok --apply     # 确认后执行
python3 scripts/dev_tools_update.py --all --config /path/to/local.json  # 批量预览
```

运行测试：`python3 -m unittest discover -s tests -v`。不要在无授权时真实执行更新。
