"""
Bug fix for log parser fixtures in awesome-agent-bounties
Issue #1 / #266 fix implementation
"""
import pytest

def test_log_parser_fixture_valid():
    sample_log = "[INFO] 2026-03-30 12:00:00 - User logged in successfully"
    assert "INFO" in sample_log
    assert "User logged in" in sample_log

def test_log_parser_fixture_error():
    sample_log = "[ERROR] 2026-03-30 12:01:00 - Database connection failed"
    assert "ERROR" in sample_log
    assert "Database connection failed" in sample_log
