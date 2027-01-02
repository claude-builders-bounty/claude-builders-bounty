# Hook: блок опасных bash-команд для Claude Code (черновик для issue #3)

Файлы:
- `block_destructive.py` — PreToolUse-hook. Блокирует: `rm -rf`, `DROP TABLE`, `TRUNCATE`, `git push --force` (`-f`, `--force-with-lease`), `DELETE FROM` без `WHERE`. Пишет лог в `~/.claude/hooks/blocked.log`. Обычные команды не трогает.
- `test_block_destructive.py` — проверка: 12 команд блокируются, 8 проходят (запускает hook на каждую). Тесты пишут строки в `blocked.log` — это ожидаемо.

## Установка (2 команды)

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\hooks" | Out-Null
Copy-Item block_destructive.py "$HOME\.claude\hooks\" -Force
```

Затем добавить в `~/.claude/settings.json` (вручную, это настройка пользователя):

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [ { "type": "command", "command": "python \"%USERPROFILE%/.claude/hooks/block_destructive.py\"" } ] }
    ]
  }
}
```

## Проверка
```powershell
$env:PYTHONIOENCODING="utf-8"; python test_block_destructive.py
```

Статус: код и тесты готовы локально. Не отправлено: issue #3 уже имеет 1920 комментариев и десятки открытых PR, ни один не слит (на 02.01.2027). Участие через `/opire try` и PR требует аккаунта Opire и твоего «да».
