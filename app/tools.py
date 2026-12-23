"""MCP client: lets the agents call the tools in mcp_server.py.

Starting the tool server takes a few seconds, so one connection is kept open and shared.
"""
import asyncio
import os
import sys
import threading
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import ROOT, settings

_loop = asyncio.new_event_loop()
threading.Thread(target=_loop.run_forever, daemon=True, name="mcp").start()
_connection: asyncio.Task | None = None  # keeps the server running
_session: asyncio.Future | None = None  # the open session, once connected


async def _connect(ready: asyncio.Future) -> None:
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "app.mcp_server"], cwd=str(ROOT),
        env={**os.environ, "DATA_DIR": str(settings.data_dir)})
    try:
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            ready.set_result(session)
            await asyncio.Event().wait()  # stay connected until cancelled
    except Exception as error:
        if not ready.done():
            ready.set_exception(error)


async def _call(name: str, arguments: dict):
    global _connection, _session
    if _session is None:
        _session = _loop.create_future()
        _connection = _loop.create_task(_connect(_session))
    mine, connection = _session, _connection
    try:
        session = await asyncio.shield(mine)
        call = asyncio.ensure_future(
            session.call_tool(name, arguments, timedelta(seconds=settings.test_timeout + 60)))
        # If the connection ends first, fail now instead of waiting for an answer that can't come.
        await asyncio.wait({call, connection}, return_when=asyncio.FIRST_COMPLETED)
        if not call.done():
            call.cancel()
            raise RuntimeError("The tool server stopped unexpectedly. Press Retry to continue.")
        return call.result()
    except Exception:
        if _session is mine:  # drop the broken connection, so the next call starts a new one
            _connection.cancel()
            _session = None
        raise


def call_tool(name: str, **arguments) -> str:
    result = asyncio.run_coroutine_threadsafe(_call(name, arguments), _loop).result()
    text = "\n".join(c.text for c in result.content if c.type == "text")
    if result.isError:
        raise RuntimeError(text)
    return text
