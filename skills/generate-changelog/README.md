# CHANGELOG 生成技能

从 Git 提交历史自动生成结构化的 `CHANGELOG.md`（Added / Fixed / Changed / Removed），可通过 `/generate-changelog` 或 `bash changelog.sh` 调用。

## 快速开始（3 步）

1. 把 `SKILL.md` 和 `changelog.sh` 放入你的项目（如项目根目录或 `.codex/skills/generate-changelog/`）。
2. 赋予执行权限：

   ```bash
   chmod +x changelog.sh
   ```

3. 生成 changelog：

   ```bash
   bash changelog.sh
   ```

   生成的内容写入 `CHANGELOG.md`；如需指定版本或输出文件：

   ```bash
   bash changelog.sh --version 1.2.0 --output CHANGELOG.md
   ```

## 选项

| 选项 | 说明 |
|---|---|
| `--from <tag>` | 从指定 tag 开始统计（默认：最新 tag） |
| `--version <ver>` | 版本标题（默认：`Unreleased`） |
| `--output <file>` | 输出文件（默认：`CHANGELOG.md`） |
| `--help` | 显示帮助 |

## 示例输出

参考 `sample-CHANGELOG.md`。

## 依赖

仅 `bash`（3.2+）与 `git`，无需安装其他工具。
