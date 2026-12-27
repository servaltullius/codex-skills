"""Expose the installed GhidraMCP headless tools over stdio without opening a project."""
import argparse
from pathlib import Path


PORTS = {"se": 8091, "ae17": 8092}


def launcher(flavor):
    return Path.home() / "Tools/ghidra-se-server" / f"start-ghidra-{flavor}.cmd"


async def forward(flavor, tool, arguments):
    import anyio
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = f"http://127.0.0.1:{PORTS[flavor]}/mcp"
    sent = False
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(105, connect=2)) as client:
            async with streamable_http_client(url, http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    with anyio.fail_after(6):
                        info = await session.initialize()
                        if info.serverInfo.name != "ghidra-mcp":
                            raise RuntimeError("Unexpected MCP server")
                        tools = (await session.list_tools()).tools
                        if not any(t.name == tool.name and t.inputSchema == tool.inputSchema
                                   and t.outputSchema == tool.outputSchema for t in tools):
                            raise RuntimeError("GhidraMCP tool schema mismatch")
                    sent = True
                    return await session.call_tool(tool.name, arguments)
    except Exception as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        if sent:
            # A transport failure may have occurred after a successful write.
            raise RuntimeError(f"{url} failed after dispatch. Check the result before retrying. {exc!r}") from exc
        path = launcher(flavor)
        action = "start" if path.is_file() else "restore and start"
        raise RuntimeError(
            f"No tool sent to {url}. Check the server and project lock. If stopped, {action} "
            f'"{path}" on Windows, then call get_program_info in this session. {exc!r}'
        ) from exc


async def serve(flavor):
    from ghidra_mcp.server import create_server
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server

    # Same capabilities as ghidra_mcp.cli.run_headless. Never execute these handlers locally.
    catalog = create_server(None, capabilities=set())
    tools = {t.name: t for t in await catalog.list_tools()}
    server = Server(catalog.name, instructions=catalog.instructions)

    @server.list_tools()
    async def list_tools():
        return list(tools.values())

    @server.call_tool()
    async def call_tool(name, arguments):
        if name not in tools:
            raise ValueError(f"Unknown headless tool: {name}")
        return await forward(flavor, tools[name], arguments)

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    import anyio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flavor", choices=PORTS)
    anyio.run(serve, parser.parse_args().flavor)
