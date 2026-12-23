import pytest

from app import tools

PROJECT = "a" * 32


def test_tools_work_and_recover_when_the_server_stops():
    tools.call_tool("save_project", project_id=PROJECT, files={"a.py": "x = 1"})
    assert tools.call_tool("read_file", project_id=PROJECT, path="a.py") == "x = 1"
    with pytest.raises(RuntimeError, match="Unsafe file path"):
        tools.call_tool("read_file", project_id=PROJECT, path="../secret")

    tools._loop.call_soon_threadsafe(tools._connection.cancel)
    with pytest.raises(Exception):
        tools.call_tool("list_files", project_id=PROJECT)
    assert tools.call_tool("list_files", project_id=PROJECT) == "a.py"
