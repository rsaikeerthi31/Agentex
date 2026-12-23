"""MCP server: the tools the AI team uses to touch the outside world.

The team starts it by itself. Any other MCP client can use it too:
    python -m app.mcp_server
"""
import asyncio

from mcp.server.fastmcp import FastMCP

from app import sandbox, workspace

server = FastMCP("ai-team-tools", log_level="WARNING")


@server.tool()
def save_project(project_id: str, files: dict[str, str]) -> str:
    """Replace a project's files with the given {path: content} mapping."""
    return f"Saved {workspace.save(project_id, files)} files"


@server.tool()
def list_files(project_id: str) -> list[str]:
    """List the files in a project."""
    root = workspace.folder(project_id)
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


@server.tool()
def read_file(project_id: str, path: str) -> str:
    """Read one file from a project."""
    return (workspace.folder(project_id) / workspace.clean_path(path)).read_text(encoding="utf-8")


@server.tool()
async def run_tests(project_id: str) -> str:
    """Run a project's pytest suite in the sandbox. Returns JSON: {passed, output}."""
    # In a thread, so other projects can use the tools meanwhile.
    result = await asyncio.to_thread(sandbox.run_tests, workspace.folder(project_id))
    return result.model_dump_json()


if __name__ == "__main__":
    server.run()
