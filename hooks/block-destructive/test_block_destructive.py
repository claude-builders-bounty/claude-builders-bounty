#!/usr/bin/env python3
"""Test suite for block_destructive.py (Claude Code PreToolUse hook).

Run from this folder:
    python -m unittest -v test_block_destructive
or:
    python test_block_destructive.py

The suite covers three families of cases:
  * normal commands that must NOT be blocked (the hook must not interfere);
  * destructive commands that MUST be blocked (issue #3 acceptance criteria);
  * trap cases: dangerous-looking text that is never executed (comments,
    quotes, echo, git commit messages) and sneaky ones that really are
    (command substitution, sh -c, eval, xargs, docker exec, heredocs).

Plus end-to-end tests of the hook protocol (stdin JSON, exit codes,
stderr message, structured log) and of --install / --check / escape hatch.
"""

import atexit
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK_SCRIPT = HERE / "block_destructive.py"

# Tests must never write to the real ~/.claude/hooks/blocked.log: hook
# subprocesses log here unless a test overrides BLOCK_DESTRUCTIVE_LOG.
_TMP_LOG_DIR = tempfile.mkdtemp(prefix="block_destructive_tests_")
atexit.register(shutil.rmtree, _TMP_LOG_DIR, ignore_errors=True)

_spec = importlib.util.spec_from_file_location("block_destructive", HOOK_SCRIPT)
bd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bd)


def blocked(command, dialect="bash"):
    """True when the analyzer blocks the command."""
    return bool(bd.analyze_command(command, dialect))


def reasons_for(command, dialect="bash"):
    return bd.analyze_command(command, dialect)


class TestNormalCommands(unittest.TestCase):
    """Everyday commands must pass untouched."""

    def test_ls(self):
        self.assertFalse(blocked("ls -la"))

    def test_cargo_test(self):
        self.assertFalse(blocked("cargo test"))

    def test_npm_run_build(self):
        self.assertFalse(blocked("npm run build"))

    def test_git_status(self):
        self.assertFalse(blocked("git status"))

    def test_git_push_normal(self):
        self.assertFalse(blocked("git push origin main"))

    def test_git_push_with_upstream_flag(self):
        self.assertFalse(blocked("git push -u origin feature"))

    def test_git_push_force_with_lease_allowed(self):
        # The issue only asks to block --force / -f.
        self.assertFalse(blocked("git push --force-with-lease"))
        self.assertFalse(blocked("git push --force-with-lease origin main"))

    def test_rm_single_file(self):
        self.assertFalse(blocked("rm file.txt"))

    def test_rm_recursive_without_force(self):
        self.assertFalse(blocked("rm -r build/"))

    def test_rm_dash_r_only_with_sudo(self):
        self.assertFalse(blocked("sudo rm -r build/"))

    def test_find(self):
        self.assertFalse(blocked("find . -name '*.tmp'"))

    def test_cat_file(self):
        self.assertFalse(blocked("cat README.md"))

    def test_python_pytest(self):
        self.assertFalse(blocked("python -m pytest -q"))

    def test_docker_compose_up(self):
        self.assertFalse(blocked("docker compose up -d"))

    def test_ps_get_child_item(self):
        self.assertFalse(blocked("Get-ChildItem -Recurse", "powershell"))

    def test_ps_git_push_normal(self):
        self.assertFalse(blocked("git push origin main", "powershell"))

    def test_semicolon_chain(self):
        self.assertFalse(blocked("cd /tmp && ls -la; echo done"))


class TestDestructiveBlocked(unittest.TestCase):
    """The patterns from issue #3 acceptance criteria."""

    def test_rm_rf(self):
        self.assertTrue(blocked("rm -rf /tmp/x"))
        self.assertIn("rm_recursive_force", reasons_for("rm -rf /tmp/x"))

    def test_rm_rf_root(self):
        self.assertTrue(blocked("rm -rf /"))

    def test_rm_fr_reversed(self):
        self.assertTrue(blocked("rm -fr /tmp/x"))

    def test_rm_separate_flags(self):
        self.assertTrue(blocked("rm -r -f /tmp/x"))

    def test_rm_long_flags(self):
        self.assertTrue(blocked("rm --recursive --force build/"))

    def test_rm_mixed_case(self):
        self.assertTrue(blocked("rm -Rf dir/"))

    def test_rm_with_sudo(self):
        self.assertTrue(blocked("sudo rm -rf /home/stefano"))

    def test_rm_absolute_path(self):
        self.assertTrue(blocked("/bin/rm -rf /tmp/x"))

    def test_rm_after_cd(self):
        self.assertTrue(blocked("cd /tmp && rm -rf x"))

    def test_rm_in_second_segment(self):
        self.assertTrue(blocked("echo ok; rm -rf /tmp/x"))

    def test_rm_inside_subshell_parens(self):
        self.assertTrue(blocked("(cd /tmp && rm -rf x)"))

    def test_rm_with_redirection(self):
        self.assertTrue(blocked("rm -rf /tmp/x > /dev/null 2>&1"))

    def test_git_push_force(self):
        self.assertTrue(blocked("git push --force"))
        self.assertIn("git_force_push", reasons_for("git push --force"))

    def test_git_push_force_short(self):
        self.assertTrue(blocked("git push -f origin main"))

    def test_git_push_force_after_remote(self):
        self.assertTrue(blocked("git push origin --force"))

    def test_git_push_force_with_global_option(self):
        self.assertTrue(blocked("git -C /repo push --force"))

    def test_git_push_force_cluster(self):
        self.assertTrue(blocked("git push -uf origin main"))

    def test_git_push_force_with_nopager(self):
        self.assertTrue(blocked("git --no-pager push -f"))

    def test_drop_table_via_psql(self):
        self.assertTrue(blocked('psql -c "DROP TABLE users"'))
        self.assertIn("sql_drop_table",
                      reasons_for('psql -c "DROP TABLE users"'))

    def test_drop_table_if_exists(self):
        self.assertTrue(blocked('psql -c "DROP TABLE IF EXISTS analytics"'))

    def test_truncate_via_mysql(self):
        self.assertTrue(blocked('mysql -e "TRUNCATE TABLE logs"'))
        self.assertIn("sql_truncate",
                      reasons_for('mysql -e "TRUNCATE TABLE logs"'))

    def test_delete_from_without_where(self):
        self.assertTrue(blocked('sqlite3 app.db "DELETE FROM sessions"'))
        self.assertIn("sql_delete_without_where",
                      reasons_for('sqlite3 app.db "DELETE FROM sessions"'))

    def test_delete_from_multistatement_without_where(self):
        self.assertTrue(blocked('psql -c "DELETE FROM a; SELECT 1"'))

    def test_delete_from_second_statement_without_where(self):
        self.assertTrue(blocked(
            'psql -c "DELETE FROM a WHERE x=1" -c "DELETE FROM b"'))

    def test_delete_from_via_heredoc(self):
        self.assertTrue(blocked("sqlite3 db <<EOF\nDELETE FROM t\nEOF"))

    def test_drop_table_via_heredoc(self):
        self.assertTrue(blocked("psql <<EOF\nDROP TABLE t\nEOF"))

    def test_ps_remove_item_recurse_force(self):
        self.assertTrue(blocked(r"Remove-Item C:\temp -Recurse -Force",
                                "powershell"))
        self.assertIn("ps_remove_item_recursive_force",
                      reasons_for(r"Remove-Item C:\temp -Recurse -Force",
                                  "powershell"))

    def test_ps_remove_item_abbreviated(self):
        self.assertTrue(blocked(r"Remove-Item C:\x -rec -fo", "powershell"))

    def test_ps_alias_rm_recurse_force(self):
        self.assertTrue(blocked(r"rm -Recurse -Force C:\x", "powershell"))

    def test_ps_git_push_force(self):
        self.assertTrue(blocked("git push --force", "powershell"))

    def test_ps_sqlcmd_drop_table(self):
        self.assertTrue(blocked('sqlcmd -Q "DROP TABLE x"', "powershell"))

    def test_ps_invoke_sqlcmd_herestring(self):
        command = 'Invoke-Sqlcmd -Query @"\nDROP TABLE x\n"@'
        self.assertTrue(blocked(command, "powershell"))

    def test_ps_pwsh_command_wrapper(self):
        self.assertTrue(blocked(
            r'pwsh -Command "Remove-Item C:\x -Recurse -Force"', "powershell"))

    def test_docker_exec_rm(self):
        self.assertTrue(blocked("docker exec mydb rm -rf /data"))

    def test_kubectl_exec_rm(self):
        self.assertTrue(blocked("kubectl exec pod -- rm -rf /x"))


class TestTrapCases(unittest.TestCase):
    """Dangerous-looking text that is never executed must NOT be blocked."""

    def test_echo_double_quoted_rm(self):
        self.assertFalse(blocked('echo "rm -rf /"'))

    def test_echo_single_quoted_rm(self):
        self.assertFalse(blocked("echo 'rm -rf /'"))

    def test_comment_line(self):
        self.assertFalse(blocked("# rm -rf /tmp/x"))

    def test_trailing_comment(self):
        self.assertFalse(blocked("ls -la  # rm -rf never runs here"))

    def test_hash_inside_word_is_literal(self):
        self.assertFalse(blocked("echo fix#123"))

    def test_git_commit_message_with_patterns(self):
        self.assertFalse(blocked('git commit -m "fix: avoid rm -rf and DROP TABLE"'))

    def test_echo_git_push_force(self):
        self.assertFalse(blocked('echo "git push --force"'))

    def test_grep_pattern(self):
        self.assertFalse(blocked('grep -r "rm -rf" .'))

    def test_printf_truncate(self):
        self.assertFalse(blocked('printf "TRUNCATE TABLE x"'))

    def test_cat_file_with_sql_text(self):
        self.assertFalse(blocked('cat notes.txt # mentions DELETE FROM t'))

    def test_delete_with_where_allowed(self):
        self.assertFalse(blocked('psql -c "DELETE FROM users WHERE id = 5"'))

    def test_delete_with_where_in_allowed(self):
        self.assertFalse(blocked(
            'mysql -e "DELETE FROM t WHERE created_at < now()"'))

    def test_select_allowed(self):
        self.assertFalse(blocked('psql -c "SELECT * FROM users"'))

    def test_rm_inside_quoted_echo_and_real_rm_elsewhere(self):
        # The echo part is harmless, the second command is real: block.
        self.assertTrue(blocked('echo "rm -rf /" && rm -rf /tmp/x'))

    def test_command_substitution_executes(self):
        self.assertTrue(blocked('echo "$(rm -rf /)"'))

    def test_backtick_substitution_executes(self):
        self.assertTrue(blocked("echo `rm -rf /`"))

    def test_sh_c_executes(self):
        self.assertTrue(blocked('sh -c "rm -rf /tmp/x"'))

    def test_eval_executes(self):
        self.assertTrue(blocked('eval "rm -rf /tmp/x"'))

    def test_xargs_executes(self):
        self.assertTrue(blocked("xargs rm -rf"))

    def test_xargs_with_flags_executes(self):
        self.assertTrue(blocked("xargs -0 rm -rf"))

    def test_docker_exec_psql_drop(self):
        self.assertTrue(blocked('docker exec db psql -c "DROP TABLE t"'))

    def test_cat_heredoc_with_rm_text_is_safe(self):
        # cat does not execute its stdin: the rm text is just data.
        self.assertFalse(blocked("cat <<EOF\nrm -rf /\nEOF"))

    def test_ls_heredoc_tag(self):
        self.assertFalse(blocked("sort <<EOF\nbanana\napple\nEOF"))

    def test_variable_assignment_not_a_command(self):
        self.assertFalse(blocked("DIR=/tmp rm file.txt"))

    def test_ps_write_host_quoted(self):
        self.assertFalse(blocked('Write-Host "rm -rf"', "powershell"))

    def test_ps_comment(self):
        self.assertFalse(blocked(r"# Remove-Item C:\ -Recurse -Force",
                                 "powershell"))

    def test_ps_remove_item_without_force(self):
        self.assertFalse(blocked(r"Remove-Item C:\temp\file.txt", "powershell"))

    def test_ps_remove_item_recurse_only(self):
        # -Recurse without -Force still prompts for confirmation.
        self.assertFalse(blocked(r"Remove-Item C:\temp -Recurse", "powershell"))

    def test_sudo_user_flag_value_skipped(self):
        self.assertTrue(blocked(
            'sudo -u postgres psql -c "DROP TABLE t"'))

    def test_env_wrapper(self):
        self.assertTrue(blocked("env FOO=1 rm -rf /tmp/x"))

    def test_time_wrapper(self):
        self.assertTrue(blocked("time rm -rf /tmp/x"))

    def test_line_continuation(self):
        self.assertTrue(blocked("rm -rf \\\n/tmp/x"))


# --------------------------------------------------------------------------
# end-to-end: the real hook protocol (stdin JSON -> exit code / stderr / log)
# --------------------------------------------------------------------------

def run_hook_process(command=None, tool="Bash", cwd="/home/stefano/project",
                     raw=None, env_extra=None, extra_args=None,
                     event_name="PreToolUse"):
    env = dict(os.environ)
    env.pop("BLOCK_DESTRUCTIVE_DISABLE", None)
    env["BLOCK_DESTRUCTIVE_LOG"] = str(Path(_TMP_LOG_DIR) / "blocked.log")
    if env_extra:
        env.update(env_extra)
    if raw is not None:
        payload = raw
    else:
        tool_input = {"command": command} if command is not None else {}
        payload = json.dumps({
            "session_id": "test-session",
            "cwd": cwd,
            "hook_event_name": event_name,
            "tool_name": tool,
            "tool_input": tool_input,
        })
    args = [sys.executable, str(HOOK_SCRIPT)]
    if extra_args:
        args.extend(extra_args)
    return subprocess.run(args, input=payload, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=env)


class TestHookProtocol(unittest.TestCase):

    def test_blocks_rm_rf_with_exit_2_and_message(self):
        proc = run_hook_process("rm -rf /tmp/x")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("BLOCKED", proc.stderr)
        self.assertIn("rm", proc.stderr)
        self.assertIn("rm -rf /tmp/x", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_allows_normal_command(self):
        proc = run_hook_process("ls -la")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, "")

    def test_allows_normal_git_push(self):
        proc = run_hook_process("git push origin main")
        self.assertEqual(proc.returncode, 0)

    def test_powershell_tool_blocked(self):
        proc = run_hook_process(r"Remove-Item C:\temp -Recurse -Force",
                                tool="PowerShell")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("BLOCKED", proc.stderr)

    def test_other_tools_ignored(self):
        proc = run_hook_process("rm -rf /", tool="Read")
        self.assertEqual(proc.returncode, 0)

    def test_missing_command_is_no_decision(self):
        proc = run_hook_process(command=None)
        self.assertEqual(proc.returncode, 0)

    def test_other_hook_event_ignored(self):
        proc = run_hook_process("rm -rf /", event_name="PostToolUse")
        self.assertEqual(proc.returncode, 0)

    def test_invalid_json_fails_closed(self):
        proc = run_hook_process(raw="{not valid json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("could not read", proc.stderr)

    def test_json_output_mode(self):
        proc = run_hook_process("rm -rf /tmp/x",
                                extra_args=["--output", "json"])
        self.assertEqual(proc.returncode, 0)
        payload = json.loads(proc.stdout)
        decision = payload["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("rm", decision["permissionDecisionReason"])

    def test_disable_escape_hatch(self):
        proc = run_hook_process("rm -rf /tmp/x",
                                env_extra={"BLOCK_DESTRUCTIVE_DISABLE": "1"})
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, "")

    def test_blocked_log_is_structured_json_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process(
                "rm -rf /tmp/x",
                cwd="/home/stefano/myproject",
                env_extra={"BLOCK_DESTRUCTIVE_LOG": str(log_file)},
            )
            self.assertEqual(proc.returncode, 2)
            lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            entry = json.loads(lines[0])
            self.assertIn("timestamp", entry)
            self.assertEqual(entry["command"], "rm -rf /tmp/x")
            self.assertEqual(entry["cwd"], "/home/stefano/myproject")
            self.assertEqual(entry["tool"], "Bash")
            self.assertEqual(entry["reasons"], ["rm_recursive_force"])
            # the timestamp must be a valid ISO-8601 date
            self.assertRegex(entry["timestamp"], r"^\d{4}-\d{2}-\d{2}T")

    def test_log_appends_and_not_written_on_allow(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            env_extra = {"BLOCK_DESTRUCTIVE_LOG": str(log_file)}
            run_hook_process("ls", env_extra=env_extra)
            self.assertFalse(log_file.exists())
            run_hook_process("git push --force", env_extra=env_extra)
            run_hook_process("rm -rf /x", env_extra=env_extra)
            lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["reasons"], ["git_force_push"])

    def test_log_directory_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "nested" / "dir" / "blocked.log"
            proc = run_hook_process("rm -rf /x",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG": str(log_file)})
            self.assertEqual(proc.returncode, 2)
            self.assertTrue(log_file.exists())


class TestCheckMode(unittest.TestCase):

    def test_check_blocks(self):
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--check", "rm -rf /"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("BLOCKED", proc.stdout)

    def test_check_allows(self):
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--check", "ls"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ALLOW", proc.stdout)

    def test_check_powershell_dialect(self):
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--check",
             "--shell", "powershell",
             r"Remove-Item C:\x -Recurse -Force"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


class TestInstall(unittest.TestCase):

    def test_install_creates_entry_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(settings.read_text(encoding="utf-8"))
            entries = data["hooks"]["PreToolUse"]
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["matcher"], "Bash|PowerShell")
            self.assertEqual(entries[0]["hooks"][0]["type"], "command")
            # exec form (re-review R1): the interpreter and the script
            # path are separate argv words, never one command string
            self.assertEqual(entries[0]["hooks"][0]["command"],
                             sys.executable)
            args = entries[0]["hooks"][0]["args"]
            self.assertEqual(len(args), 1)
            self.assertEqual(os.path.normcase(os.path.normpath(args[0])),
                             os.path.normcase(os.path.normpath(str(HOOK_SCRIPT))))
            # second run: no duplicate
            proc2 = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True)
            self.assertEqual(proc2.returncode, 0)
            data2 = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data2["hooks"]["PreToolUse"]), 1)

    def test_install_preserves_existing_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            original = {
                "model": "sonnet",
                "hooks": {
                    "PreToolUse": [
                        {"matcher": "Edit",
                         "hooks": [{"type": "command", "command": "echo hi"}]}
                    ]
                },
            }
            settings.write_text(json.dumps(original, indent=2), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data["model"], "sonnet")
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)
            self.assertEqual(data["hooks"]["PreToolUse"][0]["matcher"], "Edit")
            # a backup of the previous file is kept
            self.assertTrue(Path(str(settings) + ".bak").exists())

    def test_install_missing_script_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(Path(tmp) / "nope.py")],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("not found", proc.stderr)

    def test_install_invalid_settings_fails_without_clobbering(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text("{broken", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(settings.read_text(encoding="utf-8"), "{broken")


class TestBareSqlStatements(unittest.TestCase):
    """SQL typed straight into the shell (no DB client) must be blocked too:
    the issue lists DROP TABLE / TRUNCATE / DELETE FROM without WHERE as
    patterns to block, not client-qualified commands only."""

    def test_bare_drop_table_blocked(self):
        self.assertTrue(blocked("DROP TABLE users"))
        self.assertIn("sql_drop_table",
                      reasons_for("DROP TABLE users"))

    def test_bare_drop_table_if_exists_blocked(self):
        self.assertTrue(blocked("drop table if exists analytics"))

    def test_bare_truncate_blocked(self):
        self.assertTrue(blocked("TRUNCATE logs"))

    def test_bare_delete_without_where_blocked(self):
        self.assertTrue(blocked("DELETE FROM sessions"))
        self.assertIn("sql_delete_without_where",
                      reasons_for("DELETE FROM sessions"))

    def test_bare_delete_with_where_allowed(self):
        self.assertFalse(blocked("DELETE FROM users WHERE id = 5"))

    def test_bare_drop_index_allowed(self):
        # The issue asks for DROP TABLE only; other DDL is out of scope.
        self.assertFalse(blocked("DROP INDEX idx_users_email"))

    def test_bare_sql_behind_wrapper(self):
        self.assertTrue(blocked("sudo DROP TABLE users"))

    def test_quoted_bare_sql_allowed(self):
        self.assertFalse(blocked('echo "DROP TABLE users"'))
        self.assertFalse(blocked('git commit -m "fix: avoid DROP TABLE"'))



class TestMultilineCommands(unittest.TestCase):
    """C1 regression: a plain newline produced a one-element (NL,) token that
    crashed the `kind, value = token` unpacking; the ValueError was swallowed
    and the command was ALLOWED. Newlines must behave like `;` separators."""

    MULTILINE_BLOCKED = [
        "rm -rf /tmp/x\n",
        "\nrm -rf /tmp/x",
        "echo ok\nrm -rf /tmp/x",
        "rm -rf /tmp/x\necho done",
        "git push --force\norigin main",
        "psql -c 'DROP TABLE demo'\n",
        "psql -c 'TRUNCATE TABLE demo'",
        "psql -c 'DELETE FROM demo'\n\n",
    ]

    def test_multiline_destructive_commands_blocked(self):
        for command in self.MULTILINE_BLOCKED:
            self.assertTrue(blocked(command), repr(command))

    def test_multiline_harmless_commands_allowed(self):
        self.assertFalse(blocked("ls\npwd"))
        self.assertFalse(blocked("echo one\necho two\n"))
        self.assertFalse(blocked("git push origin main\n"))

    def test_newline_rm_rf_blocked_end_to_end(self):
        proc = run_hook_process("rm -rf /tmp/x\n")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("BLOCKED", proc.stderr)
        self.assertNotIn("internal error", proc.stderr)

    def test_newline_harmless_allowed_end_to_end(self):
        proc = run_hook_process("ls\npwd")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, "")

    def test_powershell_newline_blocked_end_to_end(self):
        proc = run_hook_process("Remove-Item C:\\temp -Recurse -Force\n",
                                tool="PowerShell")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("internal error", proc.stderr)

    def test_check_mode_multiline_no_traceback(self):
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--check", "rm -rf demo\n"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("BLOCKED", proc.stdout)


class TestGitPushOptionValues(unittest.TestCase):
    """`git push -o <opt>`: the option value must be consumed, never read
    as a force flag (`-ofoo` used to be reported as force). `-P` is NOT a
    git push option (re-review R3) and gets no special treatment."""

    def test_attached_option_value_not_force(self):
        self.assertFalse(blocked("git push -ofoo origin main"))

    def test_separate_option_value_not_force(self):
        self.assertFalse(blocked("git push -o foo origin main"))

    def test_option_value_containing_f_not_force(self):
        self.assertFalse(blocked("git push -o ci.force origin main"))
        self.assertFalse(blocked("git push -P push.option=1 origin main"))

    def test_push_option_then_real_force_blocked(self):
        self.assertTrue(blocked("git push -o foo --force origin main"))
        self.assertTrue(blocked("git push -o foo -f origin main"))

    def test_force_still_blocked(self):
        self.assertTrue(blocked("git push -f origin main"))
        self.assertTrue(blocked("git push --force origin main"))
        self.assertTrue(blocked("git push -uf origin main"))
        self.assertTrue(blocked("git push origin main --force"))


class TestSqlCommentsAndLiterals(unittest.TestCase):
    """A WHERE hidden in an SQL comment is not a real WHERE; destructive
    text inside a quoted literal is not executed SQL."""

    def test_where_in_line_comment_does_not_count(self):
        self.assertTrue(blocked("psql -c 'DELETE FROM demo -- WHERE id=4'"))
        self.assertIn("sql_delete_without_where",
                      reasons_for("psql -c 'DELETE FROM demo -- WHERE id=4'"))

    def test_where_in_block_comment_does_not_count(self):
        self.assertTrue(blocked("psql -c 'DELETE FROM t /* WHERE 1=1 */'"))

    def test_where_in_hash_comment_does_not_count(self):
        self.assertTrue(blocked("mysql -e 'DELETE FROM t # WHERE x'"))

    def test_real_where_allowed(self):
        self.assertFalse(blocked("psql -c 'DELETE FROM t WHERE id=1'"))

    def test_destructive_text_in_literal_allowed(self):
        self.assertFalse(blocked("psql -c \"SELECT 'DROP TABLE x'\""))

    def test_where_value_in_literal_is_still_a_where(self):
        self.assertFalse(blocked(
            "psql -c \"DELETE FROM t WHERE note = 'drop table t'\""))

    def test_bare_sql_where_in_comment_blocked(self):
        self.assertTrue(blocked("DELETE FROM sessions -- wipe everything"))

    def test_client_flags_are_not_sql(self):
        self.assertFalse(blocked(
            "sqlcmd --query 'DELETE FROM t WHERE id=1' --server x"))
        self.assertTrue(blocked(
            "sqlcmd --query 'DELETE FROM t' --server x"))


class TestPowerShellScriptBlocks(unittest.TestCase):
    """`-Recurse:$true` boolean switches and script blocks (`if (...) { ... }`,
    `foreach`, `switch`) used to pass unanalysed."""

    def test_recurse_true_force_true_blocked(self):
        self.assertTrue(blocked("Remove-Item demo -Recurse:$true -Force:$true",
                                "powershell"))

    def test_recurse_false_not_counted(self):
        self.assertFalse(blocked("Remove-Item demo -Recurse:$false -Force:$true",
                                 "powershell"))

    def test_mixed_boolean_and_abbreviated(self):
        self.assertTrue(blocked("Remove-Item demo -Recurse -Force:$true",
                                "powershell"))
        self.assertTrue(blocked("Remove-Item demo -rec:$true -fo:$true",
                                "powershell"))

    def test_if_script_block_blocked(self):
        self.assertTrue(blocked(
            "if ($true) { Remove-Item demo -Recurse -Force }", "powershell"))

    def test_foreach_script_block_blocked(self):
        self.assertTrue(blocked(
            "foreach ($f in Get-ChildItem) { Remove-Item $f -Recurse -Force }",
            "powershell"))

    def test_switch_script_block_blocked(self):
        self.assertTrue(blocked(
            "switch ($x) { default { Remove-Item demo -Recurse -Force } }",
            "powershell"))

    def test_script_block_without_force_allowed(self):
        self.assertFalse(blocked(
            "if ($true) { Remove-Item demo -Recurse }", "powershell"))

    def test_normal_script_block_allowed(self):
        self.assertFalse(blocked(
            "if ($x) { Get-ChildItem demo -Recurse -Force }", "powershell"))

    def test_bash_if_then_blocked(self):
        self.assertTrue(blocked("if true; then rm -rf /x; fi"))

    def test_bash_for_loop_blocked(self):
        self.assertTrue(blocked("for f in a b; do rm -rf $f; done"))


class TestRmDashDash(unittest.TestCase):
    """Everything after `--` is a path, never a flag."""

    def test_dash_dash_ends_option_parsing(self):
        self.assertFalse(blocked("rm -- -rf dir"))
        self.assertFalse(blocked("rm -r -- -rf dir"))

    def test_real_flags_before_dash_dash_still_blocked(self):
        self.assertTrue(blocked("rm -rf -- -r dir"))


class TestProtocolAndLogging(unittest.TestCase):
    """Protocol errors and internal errors are logged (never silent), the
    log carries the project path, is private on POSIX, and survives
    concurrent hooks and non-ASCII commands."""

    def test_invalid_json_logs_protocol_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process(raw="{not valid json",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file)})
            self.assertEqual(proc.returncode, 2)
            raw_log = log_file.read_text(encoding="utf-8")
            entry = json.loads(raw_log.strip())
            self.assertEqual(entry["event"], "protocol_error")
            # the raw stdin is never stored
            self.assertNotIn("not valid json", raw_log)

    def test_non_object_input_logs_protocol_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process(raw="[]",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file)})
            self.assertEqual(proc.returncode, 2)
            entry = json.loads(log_file.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["event"], "protocol_error")

    def test_block_message_discourages_retry_through_claude(self):
        proc = run_hook_process("rm -rf /tmp/x")
        self.assertEqual(proc.returncode, 2)
        # the message must not invite Claude to retry the destructive
        # operation; it points to the user's own terminal instead
        self.assertIn("Do not retry the destructive", proc.stderr)
        self.assertIn("own terminal", proc.stderr)
        self.assertNotIn("and retry.", proc.stderr)

    def test_log_entry_has_project_path_with_cwd_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process("rm -rf /x",
                                    cwd="/work/project/subdir",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file)})
            self.assertEqual(proc.returncode, 2)
            entry = json.loads(log_file.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["cwd"], "/work/project/subdir")
            self.assertEqual(entry["project_path"], "/work/project/subdir")
            self.assertEqual(entry["event"], "blocked")

    def test_claude_project_dir_wins_over_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process("rm -rf /x",
                                    cwd="/work/project/subdir",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file),
                                               "CLAUDE_PROJECT_DIR":
                                               "/work/project"})
            self.assertEqual(proc.returncode, 2)
            entry = json.loads(log_file.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["project_path"], "/work/project")
            self.assertEqual(entry["cwd"], "/work/project/subdir")

    @unittest.skipIf(os.name == "nt", "POSIX file permissions")
    def test_log_file_created_with_owner_only_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process("rm -rf /x",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file)})
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(log_file.stat().st_mode & 0o777, 0o600)

    def test_concurrent_blocks_are_all_logged(self):
        commands = ["rm -rf /tmp/concurrent-%d" % i for i in range(8)]
        env = dict(os.environ)
        env.pop("BLOCK_DESTRUCTIVE_DISABLE", None)
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            env["BLOCK_DESTRUCTIVE_LOG"] = str(log_file)
            procs = []
            try:
                for command in commands:
                    payload = json.dumps({
                        "session_id": "race", "cwd": "/w",
                        "hook_event_name": "PreToolUse", "tool_name": "Bash",
                        "tool_input": {"command": command}}).encode("utf-8")
                    procs.append(subprocess.Popen(
                        [sys.executable, str(HOOK_SCRIPT)], stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        env=env))
                for proc, payload in zip(procs,
                                         [json.dumps({
                         "session_id": "race", "cwd": "/w",
                         "hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": c}}).encode("utf-8")
                      for c in commands]):
                    proc.communicate(payload, timeout=30)
                lines = log_file.read_text(encoding="utf-8").strip().splitlines()
                self.assertEqual(len(lines), len(commands))
                seen = set()
                for line in lines:
                    entry = json.loads(line)
                    self.assertEqual(entry["event"], "blocked")
                    seen.add(entry["command"])
                self.assertEqual(seen, set(commands))
            finally:
                for proc in procs:
                    if proc.poll() is None:
                        proc.kill()

    def test_unicode_command_blocked_and_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "blocked.log"
            proc = run_hook_process("rm -rf diré",
                                    env_extra={"BLOCK_DESTRUCTIVE_LOG":
                                               str(log_file)})
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertNotIn("internal error", proc.stderr)
            self.assertIn("BLOCKED", proc.stderr)
            entry = json.loads(log_file.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["command"], "rm -rf diré")


class TestInstallCleanHome(unittest.TestCase):
    """The documented installer must work even without ~/.claude."""

    def _fake_home_env(self, home):
        env = dict(os.environ)
        env.pop("BLOCK_DESTRUCTIVE_DISABLE", None)
        if os.name == "nt":
            env["USERPROFILE"] = str(home)
            env["HOMEDRIVE"] = str(home)[:2]
            env["HOMEPATH"] = str(home)[2:] or "\\"
        else:
            env["HOME"] = str(home)
        return env

    def test_invalid_settings_leave_installed_copy_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            script = home / ".claude" / "hooks" / HOOK_SCRIPT.name
            script.parent.mkdir(parents=True)
            script.write_bytes(b"# local version")
            settings = home / ".claude" / "settings.json"
            settings.write_bytes(b"{broken")
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install"],
                capture_output=True, env=self._fake_home_env(home))
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(script.read_bytes(), b"# local version")
            self.assertEqual(settings.read_bytes(), b"{broken")

    def test_readme_install_steps_on_empty_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            env = self._fake_home_env(home)
            hooks_dir = home / ".claude" / "hooks"
            installed = hooks_dir / HOOK_SCRIPT.name
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install"],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            settings = home / ".claude" / "settings.json"
            self.assertTrue(settings.exists())
            data = json.loads(settings.read_text(encoding="utf-8"))
            entries = data["hooks"]["PreToolUse"]
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["matcher"], "Bash|PowerShell")
            self.assertEqual(installed.read_bytes(), HOOK_SCRIPT.read_bytes())
            handler = entries[0]["hooks"][0]
            self.assertEqual(handler["args"], [str(installed.resolve())])
            original = settings.read_bytes()
            installed.write_text("# older version", encoding="utf-8")
            for source in (HOOK_SCRIPT, installed):
                update = subprocess.run(
                    [sys.executable, str(source), "--install"],
                    capture_output=True, env=env)
                self.assertEqual(update.returncode, 0, update.stderr)
                self.assertEqual(installed.read_bytes(), HOOK_SCRIPT.read_bytes())
                self.assertEqual(settings.read_bytes(), original)
            # and the hook actually blocks when run from the installed copy
            blocked_log = home / ".claude" / "hooks" / "blocked.log"
            env["BLOCK_DESTRUCTIVE_LOG"] = str(blocked_log)
            payload = json.dumps({
                "session_id": "install-test", "cwd": str(home),
                "hook_event_name": "PreToolUse", "tool_name": "Bash",
                "tool_input": {"command": "rm -rf /tmp/x"}}).encode("utf-8")
            proc2 = subprocess.run(
                [sys.executable, str(hooks_dir / "block_destructive.py")],
                input=payload, capture_output=True, env=env)
            self.assertEqual(proc2.returncode, 2)
            self.assertTrue(blocked_log.exists())


class TestInstallMatcherVerification(unittest.TestCase):
    """--install must not report "already installed" when the existing
    entry guards a different matcher (e.g. only Edit)."""

    def test_edit_only_entry_does_not_satisfy_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            original = {
                "hooks": {
                    "PreToolUse": [
                        {"matcher": "Edit",
                         "hooks": [{"type": "command",
                                    "command": "echo hi"}]}
                    ]
                },
            }
            settings.write_text(json.dumps(original), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            entries = data["hooks"]["PreToolUse"]
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[1]["matcher"], "Bash|PowerShell")

    def test_same_path_under_bash_only_matcher_installs_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            original = {
                "hooks": {
                    "PreToolUse": [
                        {"matcher": "Bash",
                         "hooks": [{"type": "command",
                                    "command": str(HOOK_SCRIPT)}]}
                    ]
                },
            }
            settings.write_text(json.dumps(original), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(HOOK_SCRIPT), "--install",
                 "--settings", str(settings),
                 "--script-path", str(HOOK_SCRIPT)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)


class TestRereviewSqlPayload(unittest.TestCase):
    """Re-review R2: SQL arguments starting with a dash were discarded,
    the attached query flag `-c'...'` was dropped, `#` was always a
    comment (in PostgreSQL it is XOR), dollar-quoted strings swallowed the
    rest, and a WHERE inside a subquery/CTE counted for the DELETE."""

    def test_dash_leading_sql_argument_blocked(self):
        self.assertTrue(blocked("psql -c '-- migration\nDROP TABLE demo;'"))
        self.assertTrue(blocked("psql -c '-- migration\nDELETE FROM demo;'"))
        self.assertTrue(blocked("mysql -e '-- migration\nTRUNCATE TABLE demo;'"))

    def test_attached_query_flag_blocked(self):
        self.assertTrue(blocked("psql -c' DROP TABLE demo'"))
        self.assertTrue(blocked("mysql -e'TRUNCATE TABLE demo'"))

    def test_hash_is_xor_in_postgres_not_a_comment(self):
        self.assertTrue(blocked("psql -c 'SELECT 1 # 2; DROP TABLE demo;'"))
        self.assertFalse(blocked("psql -c 'SELECT 1 # 2'"))

    def test_hash_comment_still_counted_for_mysql(self):
        # in MySQL `#` hides the WHERE, so the DELETE has none
        self.assertTrue(blocked("mysql -e 'DELETE FROM t # WHERE x'"))

    def test_dollar_quoted_string_is_not_swallowed(self):
        self.assertTrue(blocked(
            "psql -c 'SELECT $q$it'\\''s OK$q$; DROP TABLE demo'"))
        self.assertFalse(blocked("psql -c 'SELECT $q$hello world$q$'"))

    def test_where_in_subquery_does_not_count(self):
        self.assertTrue(blocked(
            "psql -c 'DELETE FROM demo RETURNING (SELECT 1 WHERE true)'"))
        self.assertTrue(blocked(
            "psql -c 'WITH q AS (SELECT id FROM a WHERE active) "
            "DELETE FROM demo'"))

    def test_where_at_delete_depth_still_allows(self):
        self.assertFalse(blocked(
            "psql -c 'DELETE FROM t WHERE id IN (SELECT id FROM keep)'"))

    def test_long_query_options_carry_sql(self):
        self.assertTrue(blocked("psql --query='DROP TABLE demo'"))
        self.assertTrue(blocked("psql --command='DROP TABLE demo'"))
        self.assertTrue(blocked("clickhouse --query='DROP TABLE demo'"))
        self.assertTrue(blocked("mysql --execute='DROP TABLE demo'"))

    def test_connection_option_values_are_not_sql(self):
        self.assertFalse(blocked("psql -d truncate -c 'SELECT 1'"))
        self.assertFalse(blocked("mysql --host=truncate -e 'SELECT 1'"))


class TestClientAndShellRegressions(unittest.TestCase):
    def check_commands(self, commands, expected, tool="Bash"):
        for command in commands:
            with self.subTest(command=command):
                with tempfile.TemporaryDirectory() as tmp:
                    log = Path(tmp) / "blocked.log"
                    proc = run_hook_process(command, tool=tool, env_extra={
                        "BLOCK_DESTRUCTIVE_LOG": str(log)})
                    self.assertEqual(proc.returncode, expected, proc.stderr)
                    self.assertEqual(proc.stdout, "")
                    if expected:
                        self.assertIn("BLOCKED", proc.stderr)
                        self.assertIn("Do not retry the destructive operation through Claude Code",
                                      proc.stderr)
                        entry = json.loads(log.read_text(encoding="utf-8"))
                        self.assertEqual(entry["event"], "blocked")
                        self.assertEqual(entry["command"], command)
                    else:
                        self.assertEqual(proc.stderr, "")
                        self.assertFalse(log.exists())

    def test_redirected_shell_commands_and_positional_data(self):
        for redir in ("2>log", ">trace", ">>trace", "2>>log"):
            for script in ("rm -rf cache", "git push --force origin staging",
                           'psql -c "DELETE FROM logs"', 'mysql -e "TRUNCATE TABLE logs"',
                           'psql -c "DROP TABLE logs"'):
                self.check_commands([f"sh {redir} -c '{script}'"], 2)
                self.check_commands([f"sh {redir} -c 'echo ok' _ '{script}'"], 0)
        for script in ('psql -c "DELETE FROM x"', 'psql -c "DROP TABLE x"',
                       'git push --force', 'rm -rf x', 'mysql -e "TRUNCATE TABLE x"'):
            self.check_commands([f"bash 2>log -e -c '{script}'"], 2)
            self.check_commands([f"bash 2>log -e -c 'echo test' _ '{script}'"], 0)
        for prefix in ("bash 2>/dev/null -c", "bash >out -c", "bash -c 2>/dev/null",
                       "bash -c -o pipefail 2>/dev/null", "bash -c -oe pipefail",
                       "bash -oc pipefail", "sh -oc errexit", "bash -Oec extglob",
                       "bash -ooc pipefail errexit", "bash 2>&1 -c", "sh -c >|out"):
            self.check_commands([prefix + " 'git push --force origin dev'"], 2)
            self.check_commands([prefix + " 'echo ok' _ 'git push --force origin dev'"], 0)

    def test_redirection_targets_are_not_arguments(self):
        self.check_commands([
            "2>/dev/null rm -rf work", ">out git push --force",
            "git 2>err push --force", '>out psql -c "DROP TABLE x"',
            "git 2>&1 push --force", "git &>log push --force",
            "git &>>log push --force", "git push --force >out 2>&1",
            "echo hi >$(git push --force)", 'true 2>"$(rm -rf cache)"',
            "true 3>>`git push --force`", "echo >out >$(rm -rf cache) >log",
            "git push -o 2>log ci --force", "rm -r >out -f work",
        ], 2)
        self.check_commands([
            "rm file >-rf", "git push origin main >--force",
            "psql -c 'SELECT 1' >'DROP TABLE x'", "echo >'$(rm -rf cache)'",
            "git push -o 2>log --force", "echo git 2>&1 push --force",
            "echo ok 2>&1 rm -rf cache", "echo >out git push --force",
            "bash 2>log script.sh -c 'rm -rf cache'",
        ], 0)

    def test_escaped_descriptor_digits(self):
        for query in ("DROP TABLE audit", "TRUNCATE TABLE audit", "DELETE FROM audit"):
            for client in ("psql -X", "mysql -N"):
                body = f"<<'Q'\n{query};\nQ"
                self.check_commands([client + r" \3" + body, client + " '3'" + body], 2)
                self.check_commands([client + " 3" + body,
                                     client + r" \3" + "<<'Q'\nSELECT 1;\nQ"], 0)

    def test_bash_syntax_checks_and_outer_expansions(self):
        for script in ("git push --force origin staging", "rm -rf cache"):
            for flags in ("-n", "-o noexec", "--noediting -n"):
                self.check_commands([f"bash {flags} <<'SQL'\n{script}\nSQL"], 0)
        self.check_commands([
            "bash -n <<'EOF'\ngit push --force\nEOF",
            "bash -n <<'SQL'\nrm -rf artifact\nSQL",
            "bash -s -n <<'SQL'\nrm -rf artifact\nSQL",
            "bash -n -c 'rm -rf demo'", "bash -enc 'git push --force'",
            "bash -c -o noexec 'rm -rf demo'", "bash -n <<'EOF'\n$(rm -rf demo)\nEOF",
        ], 0)
        self.check_commands([
            "bash -x <<'SQL'\nrm -rf artifact\nSQL",
            "bash -s -x <<'SQL'\nrm -rf artifact\nSQL",
            "bash -n +n -c 'rm -rf demo'", "bash -o noexec +o noexec -c 'rm -rf demo'",
            "bash -n <<EOF\n$(git push --force)\nEOF",
            'bash -n -c "$(rm -rf demo)"', "bash -in -c 'rm -rf demo'",
        ], 2)

    def test_psql_meta_argument_quotes_and_escapes(self):
        for meta in (r"\echo 'phase\nstart'", r"\set msg 'part\tone'", r"\echo 'C:\\tmp'",
                     r"\echo 'it''s ok'", r"\echo 'a\\b'", r"\echo 'a\g'",
                     r"\echo 'it\'s ok' \echo 'DROP TABLE x'", r"\dt", r"\conninfo", r"\x on",
                     r"\d", r"\d+", r"\du", r"\dn", r"\l"):
            prefix = "psql <<'SQL'\n" + meta + "\n"
            self.check_commands([prefix + query + ";\nSQL" for query in (
                "DROP TABLE logs", "DELETE FROM logs", "TRUNCATE TABLE logs")], 2)
            self.check_commands([prefix + query + ";\nSQL" for query in (
                "SELECT 1", "DELETE FROM logs WHERE id=2")], 0)
        for meta in (r"\echo 'before\nafter'", r"\echo 'phase\t1'"):
            prefix = 'psql -X <<<"' + meta + "\n"
            self.check_commands([prefix + 'DROP TABLE abc;"'], 2)
            self.check_commands([prefix + 'SELECT 1;"'], 0)
        self.check_commands([
            "psql <<'Q'\n\\echo 'a\\g' \\\\ DROP TABLE x;\nQ",
            "psql <<'Q'\nDELETE FROM x \\echo 'a\\g' \\g\nSELECT 1 WHERE true;\nQ",
        ], 2)
        self.check_commands([
            "psql <<'Q'\nDELETE FROM x\n\\echo 'a\\g'\nWHERE id=1;\nQ",
            "psql <<'Q'\n\\echo 'a\\nDROP TABLE x' \\echo 'DELETE FROM y'\nSELECT 1;\nQ",
        ], 0)

    def test_tsql_delete_scope_and_nested_comments(self):
        for client, tool in (("sqlcmd -Q", "Bash"), ("osql -Q", "Bash"),
                             ("Invoke-Sqlcmd -Query", "PowerShell")):
            self.check_commands([f'{client} "{query}"' for query in (
                "DELETE FROM dbo.items\nSELECT 1 WHERE 1=1",
                "DELETE FROM dbo.items\nUPDATE dbo.foo SET x=1 WHERE id=2",
                "DELETE FROM dbo.items WHERE a=0\nDELETE FROM dbo.logs",
                "DELETE FROM dbo.items /* outer /*test*/ WHERE id=2 */",
                "SELECT /* outer /*test*/ text */ 1 TRUNCATE TABLE x",
            )], 2, tool)
            self.check_commands([f'{client} "{query}"' for query in (
                "SELECT /* outer /*test*/ TRUNCATE TABLE x */ 1",
                "SELECT /* outer /*test*/ DELETE FROM x */ 1",
                "DELETE FROM dbo.items WHERE id=1\nSELECT 'DROP TABLE x'",
                "DELETE FROM dbo.items WHERE id IN (SELECT id FROM y)",
                "DELETE FROM i FROM items i JOIN (SELECT id FROM y) t ON t.id=i.id WHERE t.id=1",
                "DELETE FROM [update] WHERE [select]=1",
            )], 0, tool)

    def test_literal_pipeline_redirects_wrappers_and_list_mode(self):
        for client in ("psql -l", "psql --list", "psql -X -l", "psql -Xl"):
            self.check_commands(["echo 'DROP TABLE x;' | " + client,
                                 client + " <<'Q'\nDROP TABLE x;\nQ"], 0)
        for client in ("psql -X", "psql -d label", "psql -Xdl", "env -C . psql",
                       "env PGUSER=app psql", "sudo -u postgres psql", "2>log psql"):
            self.check_commands(["echo 'DROP TABLE x;' | " + client], 2)
            self.check_commands(["echo 'SELECT 1;' | " + client], 0)
        for prod in ("echo 'DELETE FROM t' 2>/dev/null", "echo 'DELETE FROM t' 2>>err",
                     "echo -n 'DELETE FROM t;'", "echo '-- initialization\nDELETE FROM t;'",
                     "printf '%s\\n' 'DELETE FROM t' 2>log", "printf 'DELETE FROM t;' 2>&1",
                     "/bin/echo 'DELETE FROM t;'"):
            self.check_commands([prod + " | psql"], 2)
            self.check_commands([prod + " >out | psql",
                                 prod.replace("DELETE FROM t", "SELECT 1") + " | psql"], 0)
        self.check_commands(["sudo -nu root rm -rf work", "/usr/bin/env -C . rm -rf work"], 2)
        self.check_commands([
            "echo sudo -nu root rm -rf work", "echo /usr/bin/env -C . rm -rf work",
            "echo 'DROP TABLE x;' &>log | psql", "echo 'DROP TABLE x;' 1>>log | psql",
            "echo 'DROP TABLE x;' | sudo -u postgres psql -c 'SELECT 1'",
            "echo 'DROP TABLE x;' | env -C . psql </dev/null",
        ], 0)

    def test_list_mode_does_not_consume_option_values(self):
        self.check_commands([
            "psql -c 'DROP TABLE x' --list", "psql -lc 'DROP TABLE x'",
            "psql -c 'DELETE FROM x' -Xl", "psql --list -f - <<<'DROP TABLE x'",
        ], 0)
        self.check_commands([
            "psql --output -l -c 'DROP TABLE x'", "psql -d -l -c 'DROP TABLE x'", "psql -Xc'DELETE FROM logs'",
            "psql -v key=--list <<<'DROP TABLE x'", "psql -- -l <<<'DROP TABLE x'",
        ], 2)

    def test_ansi_c_arguments_and_scripts(self):
        self.check_commands([
            "bash 2>/dev/null -c $'git push --force origin dev'",
            "bash -c $'rm -rf cache'",
            r"psql -c $'-- cleanup\nDROP TABLE foo;'",
            "mysql -e $'TRUNCATE TABLE foo'",
            "psql -c $'DELETE FROM foo'",
            "git push $'--force'", "rm $'-rf' tmp",
            "psql <<< $'DELETE FROM foo'",
            r"git push --fo$'\x72ce'", r"rm $'\055rf' tmp",
            r"bash -c $'rm\t-rf cache'", r"bash <<< $'echo ok\ngit push -f'",
            r"printf '%s' $'-- cleanup\nDELETE FROM logs;' | psql",
            r"bash -c $'echo $(rm -rf cache)'",
        ], 2)
        self.check_commands([
            "git push $'--force-with-lease'", "rm $'-r' tmp",
            r"rm $'\\x2drf' tmp", r"psql -c $'SELECT \'DROP TABLE foo\''",
            r"mysql -e $'-- TRUNCATE TABLE foo\nSELECT 1'",
            "psql <<< $'DELETE FROM foo WHERE id=2'",
            "bash -n -c $'rm -rf cache'",
            "bash -c 'echo ok' _ $'git push --force'",
            "printf '%s' $'$(rm -rf cache) `git push --force`'",
            "echo ok >$'$(rm -rf cache)'",
        ], 0)

    def test_ansi_c_escaped_apostrophes(self):
        self.check_commands([
            r"printf $'It\'s ready\n'; git push --force origin dev",
            r"echo ok >$'it\'s.log'; rm -rf cache",
            r"echo $(printf $'it\'s )'; rm -rf cache)",
        ], 2)
        for command in ("git push --force origin dev", "rm -rf cache",
                        'psql -c "DROP TABLE logs"', 'mysql -e "TRUNCATE TABLE logs"',
                        'psql -c "DELETE FROM logs"'):
            self.check_commands([
                r"printf '%s' $'it\'s ok; " + command + "; more'",
                r"echo ok >$'it\'s ok; " + command + "; more'",
            ], 0)

    def test_exec_forwards_literal_stdin(self):
        for wrapper in ("docker exec -i app", "docker exec --interactive app",
                        "podman exec -it -u root app", "helm exec -i app",
                        "kubectl exec -i pod --", "kubectl exec pod --stdin --",
                        "kubectl exec -n dev pod -it -c worker --"):
            self.check_commands([
                f"echo 'DROP TABLE sample;' | {wrapper} psql",
                f"{wrapper} mysql -N <<'SQL'\nTRUNCATE TABLE sample;\nSQL",
                f"{wrapper} psql <<< $'DELETE FROM sample;'",
            ], 2)
        self.check_commands([
            "echo 'TRUNCATE TABLE sample;' | kubectl exec -i pod -- psql",
            "echo 'DELETE FROM sample;' | docker exec -i app psql",
            "cat <<'SQL' | sudo docker exec --interactive=true app env psql\nDROP TABLE x;\nSQL",
            "printf '%s' 'DELETE FROM x' | kubectl exec --stdin=true pod -- mysql",
            "echo 'DROP TABLE x' | docker exec -ti app sqlite3 db",
        ], 2)

    def test_compose_exec_subcommand_position(self):
        self.check_commands([
            "docker-compose --context qa -f exec exec db rm -rf cache",
            "docker --context exec compose -p exec exec db rm -rf cache",
        ], 2)
        for compose in ("docker compose", "docker-compose"):
            self.check_commands([
                f"{compose} run --rm --entrypoint /bin/echo app docker exec db rm -rf cache",
                f'{compose} run --rm app printf "%s " docker exec db git push --force',
                f"echo 'DROP TABLE audit9;' | {compose} run --rm app echo docker exec db psql",
                f"{compose} -p exec run --rm app echo docker exec db rm -rf cache",
            ], 0)
            self.check_commands([
                f"{compose} -p exec exec -T db psql -c 'DROP TABLE audit9;'",
                f"{compose} -p exec exec -T db psql <<< 'DROP TABLE audit9;'",
                f"{compose} --profile exec --project-name=qa exec db git push --force",
                f'{compose} run --rm --entrypoint /bin/echo app "$(git push --force)"',
            ], 2)

    def test_compose_exec_stdin_defaults(self):
        sql = " db psql <<< 'DROP TABLE r8audit;'"
        self.check_commands(["docker --context compose exec" + sql], 0)
        self.check_commands(["docker --context exec compose exec -T" + sql], 2)
        for compose in ("docker compose", "docker-compose"):
            self.check_commands([
                f"{compose} exec -T db psql <<'SQL'\nDROP TABLE r8audit;\nSQL",
                f"{compose} exec -T db mysql <<< 'DELETE FROM r8audit;'",
                f"{compose} exec -T db bash <<'CMD'\nrm -rf r8audit\nCMD",
                f"echo 'DROP TABLE r8audit;' | {compose} -f test.yml exec --no-tty db psql",
                f"{compose} exec --index 2 db psql <<< 'DROP TABLE r8audit;'",
            ], 2)
            self.check_commands([
                f"{compose} exec -T --interactive=false db mysql <<< 'DELETE FROM r8audit;'",
                f"echo 'DROP TABLE r8audit;' | {compose} exec -T -d db psql",
                f"{compose} exec -T db psql <<< 'SELECT 1'",
            ], 0)

    def test_exec_short_option_groups(self):
        self.check_commands([
            "kubectl exec -qi demo -- psql <<'SQL'\nDROP TABLE r8audit;\nSQL",
            "kubectl exec demo -iq -- mysql <<< 'TRUNCATE TABLE r8audit;'",
            "docker exec -iuroot demo psql <<< 'DELETE FROM r8audit;'",
            "docker exec -iu root demo psql <<< 'DELETE FROM r8audit;'",
            "echo 'DROP TABLE r8audit;' | kubectl exec -ic sidecar demo -- psql",
        ], 2)
        for wrapper in ("docker exec {} demo", "kubectl exec {} demo --"):
            for flags in ("-it=false", "-i -t=false"):
                self.check_commands([wrapper.format(flags) + " psql <<< 'DROP TABLE r8pair;'"], 2)
            self.check_commands([wrapper.format("-ti=false") + " psql <<< 'DROP TABLE r8pair;'"], 0)
        self.check_commands([
            "kubectl exec -csidecar demo -- psql <<< 'DROP TABLE r8pair;'",
            "docker exec -teNOTE=interactive demo psql <<< 'DROP TABLE r8pair;'",
        ], 0)

    def test_detached_exec_ignores_only_local_stdin(self):
        self.check_commands([
            "echo 'DROP TABLE r8audit;' | docker exec -d -i demo psql",
            "docker exec --interactive --detach demo mysql <<< 'TRUNCATE TABLE r8audit;'",
            "docker exec -id demo bash <<'CMD'\nrm -rf r8audit\nCMD",
        ], 0)
        self.check_commands([
            "docker exec -id=false demo psql <<< 'DROP TABLE r8audit;'",
            "docker exec -di --detach=false demo psql <<< 'DROP TABLE r8audit;'",
            "docker exec -di demo psql -c 'DROP TABLE r8audit;'",
            "docker exec -di demo psql <<< \"$(git push --force)\"",
        ], 2)

    def test_exec_disconnected_stdin_still_checks_arguments_and_substitutions(self):
        for wrapper in ("docker exec -u root db", "kubectl exec -n dev db --",
                        "docker exec --interactive=false app", "kubectl exec --stdin=false pod --",
                        "podman exec -t db", "helm exec db", "docker exec -i=false db",
                        "kubectl exec -i pod --stdin=false --", "docker exec -uadmin db"):
            self.check_commands([
                f"echo 'DELETE FROM sample;' | {wrapper} psql",
                f"{wrapper} psql -X <<'SQL'\nDROP TABLE sample;\nSQL",
                f"{wrapper} mysql <<< 'TRUNCATE TABLE sample;'",
            ], 0)
        self.check_commands([
            "docker exec --interactive=false app psql <<'SQL'\nDROP TABLE sample;\nSQL",
            "kubectl exec --stdin=false pod -- psql <<'SQL'\nDROP TABLE sample;\nSQL",
            "docker exec app bash <<< 'rm -rf artifact'",
        ], 0)
        self.check_commands([
            "docker exec --interactive=false app psql -c 'DROP TABLE sample;'",
            "kubectl exec pod -- mysql -e 'TRUNCATE TABLE sample;'",
            "docker exec app psql <<SQL\n$(git push --force)\nSQL",
            "kubectl exec pod -- psql <<< \"$(rm -rf artifact)\"",
        ], 2)

    def test_exec_input_precedence(self):
        pipe = "echo 'DROP TABLE sample;' | "
        for client, query in (("docker exec -i app psql", "-c 'SELECT 1'"),
                              ("kubectl exec -i pod -- mysql", "-e 'SELECT 1'")):
            self.check_commands([
                pipe + client + " </dev/null", pipe + client + " <<< 'SELECT 1'",
                pipe + client + " <<'SQL'\nSELECT 1;\nSQL",
                pipe + client + " " + query,
                f"{client} {query} <<< 'DELETE FROM sample;'",
                f"{client} {query} <<'SQL'\nDROP TABLE sample;\nSQL",
            ], 0)
            self.check_commands([
                pipe + client + " 2>log", f"echo ok | {client} <<< 'DELETE FROM sample;'",
            ], 2)
        self.check_commands([pipe + "docker exec -i app psql -c 'SELECT 1' -f -"], 2)
        self.check_commands([
            pipe + "docker exec -i app psql --list", pipe + "docker exec -i app psql -f query.sql",
            pipe + "docker exec -i app sqlite3 db 'SELECT 1'",
            "echo 'DROP TABLE sample;' >out | kubectl exec -i pod -- psql",
        ], 0)

    def test_printf_decoded_newline_pipeline(self):
        for fmt in (r"'%s\n'", r"$'%s\n'", "'%s\n'"):
            self.check_commands([f"printf {fmt} 'DROP TABLE sample;' | psql",
                                 f"printf {fmt} 'DELETE FROM t' | docker exec -i app mysql"], 2)
            self.check_commands([f"printf {fmt} 'DROP TABLE sample;' >out | psql",
                                 f"printf {fmt} 'SELECT 1;' | psql"], 0)

    def test_eval_inherits_simple_command_stdin(self):
        self.check_commands([
            "eval psql <<'SQL'\nDROP TABLE sample;\nSQL",
            "eval -- psql <<< $'DELETE FROM sample;'",
            "eval bash <<'CMD'\nrm -rf artifact\nCMD",
            "eval -- 'bash -s' <<'CMD'\ngit push --force origin staging\nCMD",
            "eval -- docker exec -i app mysql <<< 'TRUNCATE TABLE sample;'",
            "eval 'psql <<< \"DROP TABLE sample;\"' <<< 'SELECT 1'",
            "echo 'DELETE FROM sample;' | eval -- psql",
        ], 2)
        self.check_commands([
            "eval 'psql </dev/null' <<< 'DROP TABLE sample;'",
            "eval 'mysql -e \"SELECT 1\"' <<< 'DELETE FROM sample;'",
            "eval 'psql -c \"SELECT 1\"' <<'SQL'\nDROP TABLE sample;\nSQL",
            "eval -- sh <<'CMD'\necho 'rm -rf artifact'\nCMD",
            "eval 'cat; psql' <<< 'DROP TABLE sample;'",
        ], 0)

    def test_eval_multiple_operands(self):
        self.check_commands([
            "eval rm -rf cache", "eval git push --force origin main",
            "eval -- rm -rf cache", "eval 'rm -rf cache'",
            "eval 'echo ok;' git push --force", "eval $'echo $(rm -rf cache)'",
        ], 2)
        self.check_commands([
            "eval -- echo rm -rf cache", "eval git push --force-with-lease",
            "eval 'echo' 'git push --force'", "eval --",
        ], 0)

    def test_container_exec_options(self):
        self.check_commands([
            "docker exec -i app rm -rf cache",
            "docker exec -it app git push --force origin dev",
            'docker exec -u root app psql -c "DROP TABLE logs"',
            "docker exec --user=root -i -- app rm -rf cache",
            'kubectl exec -n dev pod -- mysql -e "TRUNCATE TABLE logs"',
            "kubectl exec -it pod -c worker -- git push --force",
            "docker exec -i app psql <<'SQL'\nDELETE FROM logs;\nSQL",
            "kubectl exec -i pod -- psql <<'SQL'\nDROP TABLE logs;\nSQL",
            "docker exec app rm -rf cache", "kubectl exec pod -- rm -rf cache",
        ], 2)
        self.check_commands([
            "docker exec -i app echo rm -rf cache",
            "docker exec -it -u root app git push --force-with-lease",
            "docker exec -e 'NOTE=rm -rf cache' app echo ok",
            "kubectl exec -n dev pod -- echo git push --force",
            "kubectl exec pod -- printf '%s' -- rm -rf cache",
            "docker exec -i app psql <<'SQL'\nDELETE FROM logs WHERE id=3;\nSQL",
        ], 0)

    def test_ansi_c_heredoc_delimiters(self):
        for delimiter, end in ((r"$'E\x4eD'", "END"), (r"$'E\116D'", "END"),
                               (r"$'E\\x4eD'", r"E\x4eD")):
            prefix = f"cat <<{delimiter}>out\nDROP TABLE demo\n{end}\n"
            self.check_commands([prefix + "git push --force"], 2)
            self.check_commands([prefix + "echo 'git push --force'"], 0)

    def test_powershell_interpolation_and_assignment_context(self):
        for prefix in ("[string]$x = ", "$x += ", "$x,$y = "):
            self.check_commands([prefix + "git push --force"], 2, "PowerShell")
            self.check_commands([prefix + "'git push --force'",
                                 prefix + "{ git push --force }"], 0, "PowerShell")
        for flags in ("-PipelineVariable row", "-OutBuffer 1", "-ProgressAction SilentlyContinue"):
            tail = " -EA Stop " + flags + " { git push --force origin }"
            self.check_commands(["1 | ForEach-Object" + tail], 2, "PowerShell")
            self.check_commands(["Write-Output" + tail], 0, "PowerShell")
        self.check_commands([
            'Write-Output @"\n$(git push --force origin main)\n"@',
            "Write-Output @'\ntext\n'@\ngit push --force",
            "Write-Output @'\ntext\n'@; git push --force",
            "git push \"$('--force')\"", "git push @('origin',1,'--force')",
        ], 2, "PowerShell")
        self.check_commands([
            'Write-Output @"\n`$(git push --force origin main)\n"@',
            "Write-Output @'\n$(git push --force origin main)\n'@",
            "git push \"$('--force-with-lease')\"", "git push -o \"$('--force')\"",
            "git push @('origin',1,'--force-with-lease')",
        ], 0, "PowerShell")

    def test_shell_script_after_interpreter_options(self):
        self.check_commands([
            "sh -c -- 'rm -rf demo'",
            "bash -c -- 'git push --force'",
            "bash -c -e 'rm -rf demo'",
            "bash -ec -- 'rm -rf demo'",
            "sh -c -- 'psql -c \"DROP TABLE demo\"'",
            "bash -c -- 'rm -rf demo' _ 'echo hi'",
            "bash -c -u 'git push --force'",
            "bash -c -- 'DELETE FROM demo'",
            "busybox sh -c 'git push --force'",
            "bash -c -o pipefail -- 'git push --force'",
            "bash -eu <<'OUT'\nrm -rf demo\nOUT",
            "bash -s -e <<'EOF'\nrm -rf demo\nEOF",
        ], 2)
        self.check_commands([
            "sh -c -- 'echo ok' _ 'rm -rf demo'",
            "bash -c -e 'echo ok' _ 'git push --force'",
            "bash -c -- 'echo \"rm -rf demo\"'",
            "busybox sh -c 'echo ok' _ 'git push --force'",
            "bash -eu script.sh -c 'rm -rf demo'",
            "bash -eu script.sh <<'OUT'\nrm -rf demo\nOUT",
            "bash -c -- 'echo ok' <<'OUT'\nrm -rf demo\nOUT",
        ], 0)

    def test_client_statement_boundaries(self):
        self.check_commands([
            "psql <<'A'\n\\set ON_ERROR_STOP on\nTRUNCATE demo;\nA",
            "psql <<'SQL'\n\\echo starting\nTRUNCATE TABLE logs;\nSQL",
            "psql <<'SQL'\nSELECT 1 \\g\nTRUNCATE logs;\nSQL",
            "psql <<'SQL'\n\\timing on\nTRUNCATE TABLE logs;\nSQL",
            "psql <<'SQL'\n\\connect app\nTRUNCATE TABLE logs;\nSQL",
            "sqlcmd -Q 'SET NOCOUNT ON\nTRUNCATE TABLE dbo.demo'",
            "sqlcmd -Q 'SELECT 1\nTRUNCATE TABLE dbo.demo'",
            "sqlcmd -Q 'BEGIN TRANSACTION\nTRUNCATE TABLE dbo.demo\nCOMMIT'",
            "Invoke-Sqlcmd -Query 'SELECT 1 TRUNCATE TABLE dbo.demo'",
            "psql <<'SQL'\nSELECT '\\echo'; DROP TABLE demo;\nSQL",
        ], 2)
        self.check_commands([
            "psql <<'SQL'\n\\echo DROP TABLE demo\nSELECT 1;\nSQL",
            "psql <<'SQL'\n\\echo DELETE FROM demo\nSELECT truncate FROM demo;\nSQL",
            "psql <<'SQL'\nSELECT 1 AS\n\\echo status\ntruncate FROM demo;\nSQL",
            "psql <<'SQL'\nSELECT 1 AS truncate \\g\nSELECT 1;\nSQL",
            "sqlcmd -Q 'SELECT 1 AS truncate FROM demo'",
            "sqlcmd -Q 'SELECT\ntruncate FROM demo'",
            "sqlcmd -Q 'SELECT [TRUNCATE TABLE dbo.demo]'",
        ], 0)

    def test_stdin_descriptor_and_overrides(self):
        for query in ("TRUNCATE demo;", "DELETE FROM demo;", "DROP TABLE demo;"):
            self.check_commands([
                f"psql <<'A' 3<<'B'\n{query}\nA\nSELECT 1;\nB",
                f"psql 3<<'A' 0<<'B'\nSELECT 1;\nA\n{query}\nB",
            ], 2)
            self.check_commands([
                f"psql <<'A' 3<<'B'\nSELECT 1;\nA\n{query}\nB",
                f"psql 3<<'A'\n{query}\nA",
                f"psql -c 'SELECT 1' <<'SQL'\n{query}\nSQL",
            ], 0)
        self.check_commands([
            "bash <<'A' 3<<'B'\nrm -rf demo\nA\necho ok\nB",
            "psql 3<<B\n$(git push --force)\nB",
            "psql </dev/null <<A\nTRUNCATE demo;\nA",
            "psql -c 'SELECT 1' -f - <<A\nTRUNCATE demo;\nA",
            "psql -c 'SELECT 1' <<A\n$(git push --force)\nA",
            "psql -d '-c' <<A\nTRUNCATE demo;\nA",
        ], 2)
        self.check_commands([
            "bash <<'A' 3<<'B'\necho ok\nA\nrm -rf demo\nB",
            "psql <<'A' </dev/null\nTRUNCATE demo;\nA",
            "psql -Xc 'SELECT 1' <<A\nTRUNCATE demo;\nA",
            "psql --command='SELECT 1' <<A\nTRUNCATE demo;\nA",
            "psql -f file.sql <<A\nTRUNCATE demo;\nA",
            "mysql -e 'SELECT 1' <<A\nDELETE FROM demo;\nA",
        ], 0)

    def test_heredoc_boundaries_and_arithmetic(self):
        self.check_commands([
            "cat <<'END'>out.txt\nhello\nEND\nrm -rf demo",
            "cat <<EOF>out\nfoo\nEOF\ngit push --force",
            "cat <<A<<B\nfoo\nA\nbar\nB\ngit push --force",
            "(( n = 1 << 2 ))\nrm -rf demo",
            "(( n = 1 << 2 ))\ngit push --force",
            "(( n = $(git push --force) << 2 ))",
            "cat <<$'END'\nhello\nEND\nrm -rf demo",
            "cat <<EOF\nhello\nE\\\nOF\nrm -rf demo",
        ], 2)
        self.check_commands([
            "cat <<'END'>out.txt\n$(git push --force)\nEND",
            "cat <<'A'<<'B'\nrm -rf demo\nA\ngit push --force\nB",
            "(( n = 1 << 2 ))\necho 'rm -rf demo'",
            "cat <<'END>X'\nrm -rf demo\nEND>X",
            "cat <<'EOF'\nE\\\nOF\nrm -rf demo\nEOF",
        ], 0)

    def test_powershell_subexpressions(self):
        self.check_commands([
            "Write-Output prefix$(git push --force)",
            "Write-Output $(git push --force)",
            "Write-Output $(Remove-Item demo -Recurse -Force)",
            "git push $(Write-Output origin) --force",
            "git push $('--force') origin main",
            "git push -o $('ci') --force",
            "git push -o $(Write-Output ci) --force",
            "Write-Output $(Get-Date); git push --force",
            "Write-Output $(Write-Output $(git push --force))",
            "psql -c $('DELETE FROM demo')",
            "Invoke-Sqlcmd -Query $('DROP TABLE demo')",
        ], 2, "PowerShell")
        self.check_commands([
            "Write-Output prefix$('DROP TABLE demo')",
            "Write-Output $('DROP TABLE demo')",
            "Write-Output $('DELETE FROM demo')",
            "Write-Output $('TRUNCATE demo')",
            "$r = $('DELETE FROM demo')",
            "Write-Output $('rm -rf demo')",
            "Write-Output $(Write-Output 'DROP TABLE demo')",
            "git push -o $('--force')",
            "git push -o $(Write-Output '--force')",
            "psql -c $('DELETE FROM demo WHERE id=2')",
        ], 0, "PowerShell")

    def test_powershell_nested_and_mixed_arguments(self):
        self.check_commands([
            "git push (('--force')) origin main",
            "$branch='main'; git push @('--force','origin',$branch)",
            "git push -o (Get-Date -Format yyyy) --force origin main",
            'Remove-Item -Path ({ "demo" }.Invoke()) -Recurse -Force',
            "git push -o ($value) --force",
            "git push -o (('ci')) --force",
            "git push @('--force',('origin'),'main')",
            "git push @('--force';'origin';'main')",
            "git push @('--force'\n'origin'\n'main')",
            "psql -c (('DELETE FROM demo'))",
            "psql -c @('DELETE FROM demo',$db)",
        ], 2, "PowerShell")
        self.check_commands([
            "git push -o (('--force'))",
            'Remove-Item -Path ({ "demo" }.Invoke()) -Recurse -Force:$false',
            "git push -o @('--force',$branch)",
            "git push -o (Get-Date -Format yyyy) --force-with-lease",
            "Write-Output @('DROP TABLE demo',$db)",
            "Write-Output (('DROP TABLE demo'))",
            "$r = ('git','push','--force')",
        ], 0, "PowerShell")

    def test_powershell_assignments_and_common_parameters(self):
        self.check_commands([
            "$x = git push --force",
            "$x=git push --force",
            "$x = Remove-Item demo -Recurse -Force",
            "$x = Invoke-Sqlcmd -Query 'DROP TABLE demo'",
            "$x = psql -c ('DELETE FROM demo')",
            "1 | ForEach-Object -ErrorAction Stop { git push --force }",
            "1 | ForEach-Object -Verbose -ErrorAction Stop { git push --force }",
            "1 | ForEach-Object -ErrorAction Stop -Process { git push --force }",
        ], 2, "PowerShell")
        self.check_commands([
            "$x = 'git push --force'",
            "$x = Write-Output 'DROP TABLE demo'",
            "$x = { git push --force }",
            "Write-Output -ErrorAction Stop { git push --force }",
            "ForEach-Object -ErrorAction Stop -InputObject { git push --force }",
        ], 0, "PowerShell")

    def test_wrapper_flags_and_literal_sql_input(self):
        self.check_commands([
            "sudo -n -u root rm -rf demo",
            "sudo -n --user root git push --force",
            "env -C . rm -rf demo",
            "echo 'TRUNCATE demo;' | psql -X",
            "echo DROP TABLE demo | psql",
            "cat <<'SQL' | psql\nDROP TABLE demo;\nSQL",
            "printf '%s' 'DELETE FROM demo;' | env psql",
            "echo 'DELETE FROM demo;' | psql -d demo",
            "echo 'TRUNCATE demo;' |\npsql",
            "printf 'DROP TABLE demo;\\n' | psql",
            "mysql -e '/*! DROP TABLE demo */'",
            "mysql -e '/*!50000 TRUNCATE TABLE demo */'",
            "mysql -e '/*! DELETE FROM demo */'",
        ], 2)
        self.check_commands([
            "sudo -n -u root echo rm -rf demo",
            "env -C . echo rm -rf demo",
            "echo 'TRUNCATE demo;' | psql -Xc 'SELECT 1'",
            "echo 'TRUNCATE demo;' | psql -X </dev/null",
            "echo 'TRUNCATE demo;' | psql --help",
            "echo 'TRUNCATE demo;' >out | psql",
            "echo <<'SQL' | psql\nDROP TABLE demo;\nSQL",
            "cat 3<<'SQL' | psql\nDROP TABLE demo;\nSQL",
            "cat <<'SQL' | psql -c 'SELECT 1'\nDROP TABLE demo;\nSQL",
            "printf 'DROP TABLE demo;\\n' | cat",
            "mysql -e '/* DROP TABLE demo */ SELECT 1'",
            "mysql -e \"SELECT '/*! DROP TABLE demo */'\"",
            "mysql -e '/*! DELETE FROM demo */ WHERE id=1'",
            "psql -c '/*! DROP TABLE demo */ SELECT 1'",
        ], 0)

    def test_sql_heredoc_preserves_identifiers_and_newlines(self):
        self.check_commands([
            "mysql <<'SQL'\nTRUNCATE `logs`;\nSQL",
            "mysql <<'SQL'\nTRUNCATE `demo`;\nSQL",
            "psql <<'SQL'\nTRUNCATE \"-demo\";\nSQL",
            "psql -n <<'SQL-END.1'\n-- deployment\nDELETE\nFROM \"where\";\nSQL-END.1",
            "psql <<'SQL'\nDELETE FROM demo RETURNING 'where';\nSQL",
            "sqlite3 app.db <<- 'END'\n\tDELETE FROM [where];\n\tEND",
            "Invoke-Sqlcmd <<'SQL'\n-- migration\nDROP TABLE demo;\nSQL",
            "<<'SQL' psql -X\nTRUNCATE demo;\nSQL",
        ], 2)
        self.check_commands([
            "psql <<'SQL'\nSELECT 'DROP TABLE demo';\nSQL",
            "psql <<EOF\nSELECT 'TRUNCATE demo';\nEOF",
            "psql <<'SQL'\nSELECT \"DELETE FROM demo\";\nSQL",
            "psql <<SQL\nDELETE FROM demo -- scope\nWHERE id=1;\nSQL",
            "mysql <<'SQL'\nSELECT `DROP TABLE demo`;\nSQL",
        ], 0)

    def test_heredoc_expansion_and_command_boundaries(self):
        self.check_commands([
            "cat <<EOF\n'$(git push --force)'\nEOF",
            "cat <<EOF\n`rm -rf demo`\nEOF",
            "cat <<A <<'B'\n$(rm -rf demo)\nA\ntext\nB",
            "psql <<'A' <<'B'\nSELECT 1;\nA\nTRUNCATE demo;\nB",
            "cat <<'EOF'\nhello\nEOF\nrm -rf demo",
            "cat <<'EOF' | git push --force\nhello\nEOF",
            "bash <<'EOF'\necho ok\nrm -rf demo\nEOF",
        ], 2)
        self.check_commands([
            "cat <<'EOF'\n$(rm -rf demo)\nEOF",
            "cat <<\\EOF\n`git push --force`\nEOF",
            "cat <<EOF\n\\$(git push --force)\nEOF",
            "cat <<'EOF'\necho ok; rm -rf demo\nEOF",
            "git push <<EOF\n--force\nEOF",
            "psql <<'A' <<'B'\nTRUNCATE demo;\nA\nSELECT 1;\nB",
        ], 0)

    def test_literal_sql_pipeline(self):
        self.check_commands([
            'echo "DROP TABLE demo" | psql',
            'printf "DELETE FROM demo;" | sqlite3 app.db',
            "printf '%s' 'DELETE FROM demo' | psql",
        ], 2)
        self.check_commands([
            'echo "DROP TABLE demo" | cat',
            'echo "DROP TABLE demo" | psql -c "SELECT 1"',
            'printf "DELETE FROM demo;" | sqlite3 app.db "SELECT 1"',
            'echo "SELECT \'DROP TABLE demo\'" | psql',
            "printf '%s' 'DELETE FROM demo WHERE id=2' | psql",
        ], 0)

    def test_bash_case_and_wrapper_arguments(self):
        self.check_commands([
            "case x in x) rm -rf demo;; esac",
            "sudo --user=root rm -rf demo",
            "env -u FOO rm -rf demo",
            "sh -c 'rm -rf demo' _ 'echo ok'",
            "bash -C -c 'rm -rf demo'",
        ], 2)
        self.check_commands([
            "case x in x) echo 'rm -rf demo';; esac",
            "sudo --user=root echo rm -rf demo",
            "env -u FOO echo rm -rf demo",
            "sh -c 'echo ok' _ 'rm -rf demo'",
        ], 0)

    def test_powershell_parenthesized_arguments(self):
        self.check_commands([
            "git push ('--force') origin main",
            "git ('push') --force origin main",
            "git push @('--force','origin','main')",
            "git push @('--force') origin main",
            "git push @(\n'--force',\n'origin',\n'main'\n)",
            "psql -c ('DROP TABLE demo')",
            "psql -c ('DELETE FROM demo')",
            "psql -c ('TRUNCATE demo')",
            "Invoke-Sqlcmd -Query ('DROP TABLE demo')",
            "Invoke-Sqlcmd -Query ('-- plan\nDROP TABLE demo')",
            "& ('git') push ('--force')",
            "mysql -e ('TRUNCATE TABLE demo')",
            "sqlite3 db ('DELETE FROM demo')",
            "Write-Output (git push --force)",
            "git push -o ('ci') --force",
        ], 2, "PowerShell")
        self.check_commands([
            "psql -c ('DELETE FROM demo WHERE id=2')",
            "Write-Output ('DROP TABLE demo')",
            "Write-Output ('git push --force')",
            "Write-Output ('rm') ('-rf')",
            "Write-Output @('rm','-rf')",
            "@('rm','-rf')",
            "if ('rm','-rf') { Write-Output ok }",
            'git push ("--force-with-lease")',
            "git push -o ('--force')",
            "git push (Write-Output 'ok' | Out-Null)",
        ], 0, "PowerShell")

    def test_powershell_block_invocation_context(self):
        body = "{ if ($true) { Write-Output ok }; git push --force }"
        self.check_commands([
            "1 | ForEach-Object -Verbose " + body,
            "$r = switch (1) { 1 " + body + " }",
            "$r = switch -Regex ('x')\n{ 'x' " + body + " }",
            "1 | Where-Object -Verbose " + body,
            "1 | ForEach-Object -Proc " + body,
            "Invoke-Command -NoNewScope " + body,
            "$r = ForEach-Object -InputObject 1 -Process " + body,
            "$r = Invoke-Command -ScriptBlock " + body,
            "& (" + body + ")", ". (" + body + ")",
            body + ".InvokeReturnAsIs()",
        ], 2, "PowerShell")
        self.check_commands([
            "1 | ForEach-Object -Verbose { Write-Output ok }",
            "$r = switch (1) { 1 { Write-Output 'git push --force' } }",
            "Write-Output -Verbose " + body,
            "Write-Output 'ForEach-Object' " + body,
            "Write-Output ('x') " + body,
            "$r = (" + body + ")",
            "Write-Output ok; " + body,
            "if ($true) { " + body + " }",
        ], 0, "PowerShell")

    def test_sql_returning_is_too_late_for_where(self):
        self.check_commands([
            'DELETE FROM "where"',
            "psql -c 'DELETE FROM demo RETURNING 1 AS where'",
            "psql -c 'DELETE FROM demo RETURNING 1 AS where, 2 AS x'",
        ], 2)
        self.check_commands([
            'DELETE FROM "where" WHERE id=1',
            "psql -c 'DELETE FROM demo WHERE id=1 RETURNING 1 AS where'",
            "psql -c 'DELETE FROM demo WHERE id IN (SELECT id FROM keep) RETURNING id'",
        ], 0)

    def test_sql_backslash_escapes_and_unicode_tags(self):
        self.check_commands([
            "psql -c \"SELECT E'it\\\\'s'; DROP TABLE demo\"",
            "mysql -e \"SELECT 'it\\\\'s ok'; DELETE FROM demo\"",
            "psql <<'SQL'\nSELECT 'path\\'; DROP TABLE demo;\nSQL",
            "psql <<'SQL'\nSELECT E'path\\\\'; TRUNCATE demo;\nSQL",
        ], 2)
        self.check_commands([
            "psql -c \"SELECT e'it\\'s DROP TABLE demo'\"",
            "mysql -e \"SELECT 'it\\\\'s DELETE FROM demo'\"",
            "psql -c 'SELECT $città$DROP TABLE demo$città$'",
        ], 0)

    def test_truncate_statement_position(self):
        self.check_commands([
            "psql -c 'SELECT 1; /* comment */ TRUNCATE ONLY \"logs\"'",
            "psql -c 'TRUNCATE\"demo\"'",
            "mysql -e 'TRUNCATE TABLE `demo`'",
        ], 2)
        self.check_commands([
            "TRUNCATE",  # no target
            "psql -c 'SELECT 1 AS truncate LIMIT 1'",
            "psql -c 'SELECT truncate FROM demo'",
            "psql -c 'SELECT 1 AS truncate UNION ALL SELECT 2'",
            "psql -c 'SELECT 1 AS truncate, 2 AS other'",
            "psql -c 'SELECT\ntruncate FROM demo'",
            "psql truncate user -c 'SELECT 1'",
            "mysql -e 'SELECT TRUNCATE (1.234, 2)'",
        ], 0)

    def test_psql_command_options(self):
        self.check_commands([
            "psql -n --command='DROP TABLE demo'",
            "psql -n -c'TRUNCATE demo'",
            "psql --command '-- migration\nDROP TABLE demo'",
            "psql -Xc'DROP TABLE demo'",
            "psql -Xc '-- note\nDROP TABLE demo'",
        ], 2)

    def test_psql_no_readline_heredoc(self):
        self.check_commands(["psql -n <<'SQL'\nDELETE FROM demo;\nSQL"], 2)

    def test_mysql_prompt_does_not_consume_query(self):
        self.check_commands([
            "mysql -p --execute='TRUNCATE TABLE demo'",
            "mysql -p -e'DELETE FROM demo'",
            "mysql -p --execute '-- note\nDROP TABLE demo'",
            "mysql -Be'TRUNCATE demo'",
        ], 2)

    def test_database_and_identifier_named_truncate(self):
        self.check_commands([
            "psql truncate -c 'SELECT 1'",
            "psql -p 5432 --command='SELECT 1 AS truncate'",
            "psql -c 'SELECT 1 AS t$truncate'",
            "mysql -psecret -D truncate -e 'SELECT 1'",
        ], 0)

    def test_dollars_in_postgres_identifiers(self):
        self.check_commands([
            "psql -c 'SELECT 1 AS x$q$; DROP TABLE demo; SELECT 1 AS y$q$'",
            "psql -c 'SELECT 1 AS x$$; DELETE FROM demo; SELECT 1 AS y$$'",
            "psql -c 'SELECT $1, x$func; DELETE FROM demo RETURNING id AS where$val'",
        ], 2)

    def test_dollar_literals_remain_data(self):
        self.check_commands([
            "psql -c 'SELECT $$DROP TABLE demo$$, $func$DELETE FROM demo$func$'",
            "psql -c 'DELETE FROM demo WHERE id = $1'",
        ], 0)

    def test_nested_postgres_comments(self):
        self.check_commands(["psql -c 'SELECT 1 /* hi /* x */ DROP TABLE demo */'"], 0)
        self.check_commands(["psql -c '/* outer /* nested */ */ DROP TABLE demo'"], 2)

    def test_where_in_sibling_cte(self):
        self.check_commands([
            "psql -c 'WITH gone AS (DELETE FROM demo RETURNING id), "
            "keep AS (SELECT 1 WHERE true) SELECT * FROM gone'",
        ], 2)
        self.check_commands([
            "psql -c 'WITH gone AS (DELETE FROM demo WHERE id=1 RETURNING id), "
            "keep AS (SELECT 1 WHERE true) SELECT * FROM gone'",
        ], 0)

    def test_mysql_comments_and_quoted_identifiers(self):
        self.check_commands([
            "mysql -e 'SELECT 2--1; DROP TABLE demo'",
            "mysql -e 'DELETE FROM `where`'",
            "sqlite3 app.db 'DELETE FROM [where]'",
        ], 2)
        self.check_commands(["mysql -e 'SELECT 1 -- DROP TABLE demo'"], 0)

    def test_for_list_do_is_data(self):
        self.check_commands(['for x in do rm -rf; do echo "$x"; done'], 0)
        self.check_commands(['for x in do; do rm -rf "$x"; done',
                             'for x in $(rm -rf demo); do echo "$x"; done'], 2)

    def test_powershell_invoked_blocks(self):
        body = "{ Remove-Item demo -Recurse -Force }"
        self.check_commands([
            "switch (1) { 1 " + body + " }",
            "switch (1)\n{\n  1 " + body + "\n}",
            "switch ('x') { 'a' { echo ok } 'x' " + body + " }",
            body + ".Invoke()", "(" + body + ").Invoke()", ". " + body,
            "1 | ForEach-Object -Process " + body,
            "1 | Where-Object -FilterScript " + body,
            "1 | ForEach-Object -Begin { echo ok } -Process { echo ok } -End " + body,
            "Invoke-Command -ScriptBlock " + body,
            "{ git push --force }.Invoke()",
        ], 2, "PowerShell")

    def test_powershell_nested_data(self):
        body = "{ if ($true) { Write-Output ok }; Remove-Item demo -Recurse -Force }"
        self.check_commands(["$x = " + body, "Write-Output " + body,
                             "Write-Output '-Process' " + body], 0, "PowerShell")

    def test_powershell_expression_preserves_outer_flags(self):
        self.check_commands([
            'Write-Output (Remove-Item demo -Recurse -Force)',
            'Remove-Item -Path (Get-ChildItem | Where-Object { $_.Name -eq "x" }) -Recurse -Force',
            'Remove-Item (& { "demo" }) -Recurse -Force',
            'Remove-Item (1 | ForEach-Object { "demo" }) -Recurse -Force',
        ], 2, "PowerShell")


class TestRereviewGitOptionValues(unittest.TestCase):
    """Re-review R3: an attached `-o` value was truncated at the first
    internal dash, which made the following --force/-f disappear."""

    def test_attached_value_with_dash_then_force_blocked(self):
        self.assertTrue(blocked("git push -o-ci --force origin main"))
        self.assertTrue(blocked("git push -o-foo -f origin main"))
        self.assertTrue(blocked("git push -uo-ci --force origin main"))

    def test_attached_value_without_force_allowed(self):
        self.assertFalse(blocked("git push -o-ci origin main"))
        self.assertFalse(blocked("git push -o-foo origin main"))

    def test_dash_p_is_not_a_push_option(self):
        # per the git spec -P does not exist for push: it must not make
        # the next word disappear as a value
        self.assertFalse(blocked("git push -P push.option=1 origin main"))


class TestRereviewCommandContext(unittest.TestCase):
    """Re-review R4: PowerShell script blocks and bash loop headers must
    be told apart from executed commands."""

    def test_script_block_in_expression_does_not_split_command(self):
        self.assertTrue(blocked(
            'Remove-Item -Path ({ "demo" }.Invoke()) -Recurse -Force',
            "powershell"))

    def test_block_passed_as_data_is_not_a_command(self):
        self.assertFalse(blocked(
            "Write-Output { Remove-Item demo -Recurse -Force }", "powershell"))
        self.assertFalse(blocked(
            "$cleanup = { Remove-Item demo -Recurse -Force }", "powershell"))

    def test_bash_loop_variable_and_list_are_data(self):
        self.assertFalse(blocked('for rm in -rf; do echo "$rm"; done'))
        self.assertFalse(blocked("for x in drop table delete; do echo $x; done"))

    def test_invoked_blocks_still_analysed(self):
        self.assertTrue(blocked(
            "if ($true) { Remove-Item demo -Recurse -Force }", "powershell"))
        self.assertTrue(blocked(
            "foreach ($f in Get-ChildItem) { Remove-Item $f -Recurse -Force }",
            "powershell"))
        self.assertTrue(blocked(
            "switch ($x) { default { Remove-Item demo -Recurse -Force } }",
            "powershell"))
        self.assertTrue(blocked("& { Remove-Item demo -Recurse -Force }",
                                "powershell"))
        self.assertTrue(blocked("for f in a b; do rm -rf $f; done"))

    def test_where_object_block_is_an_invoked_block(self):
        self.assertTrue(blocked(
            "Get-ChildItem . | Where-Object { Remove-Item $_ -Recurse -Force }",
            "powershell"))


class TestInstallRegistrationVerification(unittest.TestCase):
    """Re-review R5: --install must compare the entry exactly (executable,
    args, synchronous mode) instead of substring-matching the script path,
    and must not duplicate entries whose matcher already covers both
    tools."""

    def _run_install(self, settings, script=HOOK_SCRIPT):
        return subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--install",
             "--settings", str(settings),
             "--script-path", str(script)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")

    def _write_entry(self, settings, matcher, handler):
        entry = {"hooks": [handler]}
        if matcher is not None:
            entry["matcher"] = matcher
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [entry]}}),
                            encoding="utf-8")

    def test_backup_path_is_not_an_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, "Bash|PowerShell",
                              {"type": "command",
                               "command": str(HOOK_SCRIPT) + ".bak"})
            proc = self._run_install(settings)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)

    def test_echo_handler_mentioning_the_path_is_not_an_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, "Bash|PowerShell",
                              {"type": "command",
                               "command": "echo " + str(HOOK_SCRIPT)})
            proc = self._run_install(settings)
            self.assertNotIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)

    def test_async_handler_is_not_a_blocking_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, "Bash|PowerShell",
                              {"type": "command", "command": sys.executable,
                               "args": [str(HOOK_SCRIPT)], "async": True})
            proc = self._run_install(settings)
            self.assertNotIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)

    def test_conditioned_handler_is_not_an_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, "Bash|PowerShell",
                              {"type": "command", "command": sys.executable,
                               "args": [str(HOOK_SCRIPT)],
                               "if": "Bash(echo *)"})
            proc = self._run_install(settings)
            self.assertNotIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 2)

    def test_omitted_matcher_with_exact_handler_is_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, None,
                              {"type": "command", "command": sys.executable,
                               "args": [str(HOOK_SCRIPT)]})
            proc = self._run_install(settings)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 1)

    def test_anchored_regex_matcher_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            self._write_entry(settings, "^(Bash|PowerShell)$",
                              {"type": "command", "command": sys.executable,
                               "args": [str(HOOK_SCRIPT)]})
            proc = self._run_install(settings)
            self.assertIn("already installed", proc.stdout)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(len(data["hooks"]["PreToolUse"]), 1)

    def test_ineffective_registrations_are_supplemented(self):
        for matcher, extra in [
            ("Bash|PowerShell", {"asyncRewake": True}),
            ("^(Edit|Bash|PowerShell|Write)Only$", {}),
            ("bash|powershell", {}),
            ("Bash|Powershell", {}),
        ]:
            with self.subTest(matcher=matcher), tempfile.TemporaryDirectory() as tmp:
                settings = Path(tmp) / "settings.json"
                handler = {"type": "command", "command": sys.executable,
                           "args": [str(HOOK_SCRIPT)]}
                self._write_entry(settings, matcher, {**handler, **extra})
                proc = self._run_install(settings)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("already installed", proc.stdout)
                entries = json.loads(settings.read_bytes())["hooks"]["PreToolUse"]
                self.assertEqual(len(entries), 2)
                self.assertEqual(entries[1], {"matcher": "Bash|PowerShell", "hooks": [handler]})

    def test_equivalent_simple_matchers_are_not_duplicated(self):
        for matcher in ("^(?:PowerShell|Bash)$", "^Bash$|^PowerShell$",
                        "Bash|Edit|PowerShell", "Bash, PowerShell"):
            with self.subTest(matcher=matcher), tempfile.TemporaryDirectory() as tmp:
                settings = Path(tmp) / "settings.json"
                self._write_entry(settings, matcher, {
                    "type": "command", "command": sys.executable, "args": [str(HOOK_SCRIPT)]})
                before = settings.read_bytes()
                proc = self._run_install(settings)
                self.assertIn("already installed", proc.stdout)
                self.assertEqual(settings.read_bytes(), before)

    def test_legacy_string_registration_is_migrated_to_exec_form(self):
        for folder in ("plain", "with spaces", "cash$HOME"):
            with tempfile.TemporaryDirectory() as tmp:
                settings = Path(tmp) / "settings.json"
                script = Path(tmp).resolve() / folder / HOOK_SCRIPT.name
                script.parent.mkdir()
                shutil.copyfile(HOOK_SCRIPT, script)
                argv = [sys.executable, str(script)]
                # Windows installers used mandatory then optional double quotes.
                commands = (['"%s" "%s"' % tuple(argv), subprocess.list2cmdline(argv)]
                            if os.name == "nt" else [shlex.join(argv)])
                options = {"timeout": 7, "statusMessage": "Checking command", "onFailure": "block"}
                for command in commands:
                    with self.subTest(command=command):
                        self._write_entry(settings, "Bash|PowerShell", {
                            "type": "command", "command": command, **options})
                        before = settings.read_bytes()
                        proc = self._run_install(settings, script)
                        self.assertEqual(proc.returncode, 0, proc.stderr)
                        self.assertIn("migrated", proc.stdout)
                        self.assertEqual(settings.with_suffix(".json.bak").read_bytes(), before)
                        after = settings.read_bytes()
                        entries = json.loads(after)["hooks"]["PreToolUse"]
                        self.assertEqual(len(entries), 1)
                        self.assertEqual(entries[0]["hooks"], [{
                            "type": "command", "command": sys.executable,
                            "args": [str(script)], **options}])
                        self.assertIn("already installed", self._run_install(settings, script).stdout)
                        self.assertEqual(settings.read_bytes(), after)


def _find_git_bash():
    """Git Bash executable, or None when Git for Windows is not there."""
    candidates = []
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    candidates.append(os.path.join(program_files, "Git", "bin", "bash.exe"))
    found = shutil.which("bash")
    if found:
        candidates.append(found)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


class TestRealLaunchThroughRegistration(unittest.TestCase):
    """Re-review R1 regression: the registration --install writes must
    actually launch the hook. On Windows the default hook shell is Git
    Bash, which ate the backslashes of an unquoted command string (exit
    127 on every command); the exec form (command + args) is launched as
    argv, with no shell re-parsing the path."""

    @staticmethod
    def _install_entry(tmp):
        script = Path(tmp) / "literal $HOME" / HOOK_SCRIPT.name
        script.parent.mkdir()
        shutil.copyfile(HOOK_SCRIPT, script)
        settings = Path(tmp) / "settings.json"
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), "--install",
             "--settings", str(settings),
             "--script-path", str(script)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")
        assert proc.returncode == 0, proc.stderr
        data = json.loads(settings.read_text(encoding="utf-8"))
        entry = data["hooks"]["PreToolUse"][0]
        assert entry["matcher"] == "Bash|PowerShell"
        return entry["hooks"][0]

    @staticmethod
    def _launch(argv, event):
        env = dict(os.environ)
        env["BLOCK_DESTRUCTIVE_LOG"] = os.devnull
        return subprocess.run(argv, input=json.dumps(event).encode("utf-8"),
                              capture_output=True, env=env)

    @staticmethod
    def _event(command, tool="Bash"):
        return {"session_id": "launch-test", "cwd": os.getcwd(),
                "hook_event_name": "PreToolUse", "tool_name": tool,
                "tool_input": {"command": command}}

    def test_exec_form_launches_and_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._install_entry(tmp)
            self.assertEqual(handler["command"], sys.executable)
            argv = [handler["command"]] + list(handler["args"])
            proc = self._launch(argv, self._event("rm -rf /tmp/x"))
            self.assertEqual(proc.returncode, 2)
            self.assertIn(b"BLOCKED", proc.stderr)
            proc = self._launch(argv, self._event("echo ok"))
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, b"")

    @unittest.skipIf(os.name != "nt", "Windows-only: Git Bash hook shell")
    def test_registration_survives_git_bash(self):
        git_bash = _find_git_bash()
        if git_bash is None:
            self.skipTest("Git Bash not installed")
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._install_entry(tmp)
            # Forward the exec-form argv unchanged, including a literal $HOME.
            argv = [git_bash, "--noprofile", "--norc", "-c", 'exec "$@"',
                    "hook", handler["command"], *handler["args"]]
            proc = self._launch(argv, self._event("rm -rf /tmp/x"))
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn(b"BLOCKED", proc.stderr)
            proc = self._launch(argv, self._event("echo ok"))
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
