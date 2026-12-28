---
layout: skill
title: "notion-to-blog"
skill_name: "notion-to-blog"
display_name: "notion-to-blog"
domain: "writing"
domain_label: "写作"
domain_order: 3
sort_key: "03-notion-to-blog"
summary: "将 Notion 页面转换为带图片的 Jekyll 文章"
description: "将 Notion 页面自动转化为 Jekyll 博客文章并推送。 工作流：运行 convert.py（全自动）→ 构建验证 → 推送 master。 当用户给出 Notion 页面/数据库 URL 要求「转换为博客文章」时使用。"
keywords: "notion-to-blog, 写作, Agent Skill, wangyiyang/skills"
install_cmd: "npx skills add wangyiyang/skills --skill notion-to-blog"
default_prompt: ""
source_url: "https://github.com/wangyiyang/skills/tree/main/skills/writing/notion-to-blog"
skill_md_url: "https://github.com/wangyiyang/skills/blob/main/skills/writing/notion-to-blog/SKILL.md"
repo_slug: "wangyiyang/skills"
source_ref: "main"
license_label: "MIT"
license_url: "https://github.com/wangyiyang/skills/blob/main/skills/writing/LICENSE"
disclaimer: ""
package_url: ""
bundled_items: []
note: ""
related_posts: []
menu: "技能"
comments: true
permalink: /skills/notion-to-blog/
---
## 工作流

### 步骤 1：提取页面 ID

从 Notion URL 中提取 32 位 hex ID，转为 UUID 格式。

```
URL:  https://www.notion.so/...f13de73301f7403994c44210f6604a28?view=...
ID:   f13de733-01f7-4039-94c4-4210f6604a28
```

**判断类型：** 用 `GET /v1/pages/{uuid}` 判断是 page 还是 database。
- 返回 `title` 属性 → 单页，走步骤 2
- 返回 `"a database, not a page"` → 数据库视图

### 步骤 2：运行自动化脚本

```bash
convert.py <page-uuid-or-url>
```

脚本自动完成：

1. 获取页面属性（标题、分类、摘要、发布日期和封面），生成 slug 和文件路径。
2. 获取完整 Markdown；内容截断或含无法转换的正文块时停止。
3. 优先使用「封面图」属性的第一张附件，否则使用页面封面；按顺序提取正文配图，保留重复引用。
4. 在临时目录下载图片，校验下载字节数和图片格式；图片不可解析、下载失败或校验不通过时停止，保留已有文章及图片。
5. 处理 Notion 标记，替换图片路径，组装 Front Matter，再写入文章及图片。
6. 自动运行 Jekyll 构建，成功后输出推送命令。

### 步骤 3：核验并推送

对照 Notion 的「封面图」属性、页面封面及正文图片，检查封面选择、图片数量、顺序、引用和下载文件；重复图片可能是有意引用，不能当作缺图或错误。确认 Jekyll 构建成功，且没有暂存无关文件后，再按用户授权推送：

```bash
git add -- _posts/{date}-{slug}.md images/posts/{date}-{slug}/
git commit -m "feat: 新增博客文章「{title}」"
git push origin master
```

无图片时省略图片目录。推送后核实 GitHub Pages 构建状态、线上页面和各张图片；未完成部署时如实报告，不声称文章已上线。

## 前置条件

```bash
export NOTION_API_TOKEN=$(cat ~/.config/notion/api_key 2>/dev/null)
export BLOG_ROOT=/path/to/jekyll-blog
```

- `BLOG_ROOT` 必须指向包含 `_config.yml` 的 Jekyll 博客根目录
- `NOTION_API_TOKEN` 或 `~/.config/notion/api_key` 二选一

## 关键约定

| 项目 | 规则 |
|---|---|
| 文件名 | `_posts/{发布日期}-{slug}.md` |
| 日期 | 从 Notion `计划发布日` 取，无则用今天 |
| 图片 | 封面为 `images/posts/{date}-{slug}/cover.{ext}`，正文配图按引用顺序编号 `01..N.{ext}`；文中使用 `{site.url}/images/posts/...` 绝对路径 |
| Front Matter | `categories` 从 Notion `系列 / 标签` 提取 |
| Feature switch | 默认全部 `false`（固定模板） |

## 已知陷阱（convert.py 已自动处理）

- **封面来源** — 「封面图」附件优先；只有该属性无附件时才使用页面封面。
- **图片引用** — 保留同一行多张图、重复引用和嵌套 alt 链接；代码块和行内代码中的图片语法不是配图。
- **图片校验** — 根据文件头识别 PNG、JPEG、GIF、WebP 并设置扩展名；响应为空、字节数不一致或格式不受支持时停止。
- **Callout 标签** — 自动移除 `<callout>`/`</callout>`，保留 `>` 引用。
- **空段落** — `<empty-block/>` 替换为空行，防止 blockquote 扩张。
- **S3 URL 过期** — 每次重新拉取以获取新签名 URL。
- **Jekyll 未来日期** — 如需当天可见用今天日期。

## FAQ

### Q: 页面是数据库视图（URL 带 `?v=...`）

convert.py 会检测并提示。需要先查询子页面列表：

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Notion-Version: 2022-06-28" \
  "https://api.notion.com/v1/databases/{uuid}/query"
```

对每个子页面分别运行 convert.py。

### Q: 需要重新拉取/更新

```bash
convert.py <uuid>
```

脚本先在临时目录完成图片下载与校验；成功后才替换旧图片目录。转换失败时检查错误，避免手动覆盖已有文章。
