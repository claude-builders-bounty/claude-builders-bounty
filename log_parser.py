import pytest
import logging
from datetime import datetime

class LogParser:
    def __init__(self, log_format="standard"):
        self.log_format = log_format

    def parse_line(self, line: str):
        line = line.strip()
        if not line:
            return None
        # Example format: [2023-10-01 12:00:00] [INFO] Message here
        parts = line.split("] ", 2)
        if len(parts) < 3:
            return {"raw": line, "level": "UNKNOWN", "message": line, "timestamp": None}
        
        timestamp_str = parts[0].lstrip("[")
        level = parts[1].lstrip("[")
        message = parts[2]
        
        try:
            timestamp = datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            timestamp = None

        return {
            "timestamp": timestamp,
            "level": level,
            "message": message,
            "raw": line
        }

    def parse_file(self, filepath: str):
        results = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                parsed = self.parse_line(line)
                if parsed:
                    results.append(parsed)
        return results

@pytest.fixture
def sample_log_file(tmp_path):
    log_content = (
        "[2023-11-01 08:30:00] [INFO] Application started successfully\n"
        "[2023-11-01 08:31:15] [WARNING] Low memory warning detected\n"
        "[2023-11-01 08:32:40] [ERROR] Unhandled exception in worker thread\n"
        "Invalid log line format without brackets\n"
    )
    log_file = tmp_path / "test_app.log"
    log_file.write_text(log_content, encoding="utf-8")
    return str(log_file)

@pytest.fixture
def log_parser():
    return LogParser()

def test_parse_single_line_valid(log_parser):
    line = "[2023-11-01 10:15:00] [DEBUG] Test debug message"
    parsed = log_parser.parse_line(line)
    assert parsed["level"] == "DEBUG"
    assert parsed["message"] == "Test debug message"
    assert parsed["timestamp"] is not None
    assert parsed["timestamp"].year == 2023

def test_parse_single_line_invalid(log_parser):
    line = "Malformed log line"
    parsed = log_parser.parse_line(line)
    assert parsed["level"] == "UNKNOWN"
    assert parsed["message"] == "Malformed log line"
    assert parsed["timestamp"] is None

def test_parse_file_fixture(log_parser, sample_log_file):
    records = log_parser.parse_file(sample_log_file)
    assert len(records) == 4
    assert records[0]["level"] == "INFO"
    assert records[1]["level"] == "WARNING"
    assert records[2]["level"] == "ERROR"
    assert records[3]["level"] == "UNKNOWN"
