---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history since the last tag (Added / Fixed / Changed / Removed). Runs via `/generate-changelog` or `bash changelog.sh`.
---

# generate-changelog

从 Git 提交历史自动生成符合 [Keep a Changelog](https://keepachangelog.com/) 风格的 `CHANGELOG.md`，提交按 [Conventional Commits](https://www.conventionalcommits.org/) 自动归类。

## 什么时候用

- 项目还没有 `CHANGELOG.md`，需要从现有 git 历史生成一份。
- 要在每次发布前，把自上一个 tag 以来的提交整理成结构化的变更记录。
- 希望通过 `/generate-changelog` 命令或直接运行 `bash changelog.sh` 完成，无需安装额外依赖。

## 先决条件

- 当前目录是一个 Git 仓库。
- 提交消息遵循 Conventional Commits（如 `feat:`、`fix:`、`docs:`、`refactor:`）；不符合约定的提交会归入 `Changed`，脚本不会报错。
- 仅依赖 `bash`（3.2+）与 `git`，可在 macOS、Linux、Git Bash 上运行。

## 用法

在仓库根目录运行：

```bash
bash changelog.sh
```

等价于 Claude Code 中的 `/generate-changelog`。

常用选项：

| 选项 | 说明 |
|---|---|
| `--from <tag>` | 从指定 tag 开始统计（默认：最新 tag） |
| `--version <ver>` | 版本标题（默认：`Unreleased`） |
| `--output <file>` | 输出文件（默认：`CHANGELOG.md`） |
| `--help` | 显示帮助 |

示例：

```bash
bash changelog.sh --version 1.2.0 --output CHANGELOG.md
bash changelog.sh --from v1.0.0
```

## 自动分类映射

| 提交类型 | 进入章节 |
|---|---|
| `feat(...)` | `### Added` |
| `fix(...)` | `### Fixed` |
| `remove(...)` / `revert(...)` | `### Removed` |
| `docs` / `refactor` / `style` / `test` / `perf` / `build` / `ci` / `chore` | `### Changed` |
| 其他/未约定提交 | `### Changed` |

带 `!` 的破坏性变更（如 `feat(api)!:`）会在条目末尾标记 `**BREAKING**`；若某分类为空，则不输出该章节，避免噪声。

## 输出示例

```markdown
## [1.2.0] - 2026-12-18

### Added
- feat(api): add shortlink endpoint (`72c7865`)

### Fixed
- fix: stop swallowing the 409 (`4e73b84`)

### Changed
- refactor: pull the retry loop out (`d01dc27`)

### Removed
- remove: drop the legacy poll cron (`a024584`)
```

已有 `CHANGELOG.md` 时，脚本只在顶部插入新版本段，旧版本记录原样保留。

## 安装

将 `SKILL.md` 与 `changelog.sh` 放入项目（例如 `.codex/skills/generate-changelog/` 或项目根目录），然后 `chmod +x changelog.sh`，即可通过 `bash changelog.sh` 或 `/generate-changelog` 调用。
