@echo off
rem claude-review wrapper for Windows cmd / PowerShell.
rem Usage: claude-review.cmd --pr https://github.com/owner/repo/pull/123
rem The real entry point is the extensionless `claude-review` Python script next
rem to this file; on macOS/Linux run `chmod +x claude-review && ./claude-review`.
python "%~dp0claude-review" %*
