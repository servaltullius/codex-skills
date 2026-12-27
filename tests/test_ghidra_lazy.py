"""Run with the GhidraMCP uv tool Python for the optional in-memory MCP tests."""
from importlib.util import find_spec
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ghidra_lazy


class TestTargets(unittest.TestCase):
    def test_fixed_targets(self):
        self.assertEqual(ghidra_lazy.PORTS, {"se": 8091, "ae17": 8092})
        for flavor in ghidra_lazy.PORTS:
            self.assertEqual(ghidra_lazy.launcher(flavor),
                             Path.home() / "Tools/ghidra-se-server" / f"start-ghidra-{flavor}.cmd")


@unittest.skipUnless(find_spec("ghidra_mcp"), "requires GhidraMCP 2.0 uv tool")
class TestMcp(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from ghidra_mcp.server import create_server

        self.backend = Mock()
        self.backend.request.return_value = {"name": "fixture"}
        server = create_server(self.backend, capabilities=set())
        server.settings.stateless_http = True
        server.settings.json_response = True
        app = server.streamable_http_app()
        self.service = server.session_manager.run()
        self.tool = next(t for t in await server.list_tools() if t.name == "get_program_info")
        client = httpx.AsyncClient
        self.enterContext(patch.object(httpx, "AsyncClient", lambda **kw: client(
            transport=httpx.ASGITransport(app=app), **kw)))

    async def test_reconnect_and_structured_result(self):
        import httpx
        with patch.object(httpx, "AsyncClient", side_effect=ConnectionRefusedError):
            with self.assertRaisesRegex(RuntimeError, "start-ghidra-ae17.cmd"):
                await ghidra_lazy.forward("ae17", self.tool, {})
        async with self.service:
            result = await ghidra_lazy.forward("ae17", self.tool, {})
        self.assertEqual(result.structuredContent, {"name": "fixture"})
        self.backend.request.assert_called_once_with("GET", "program_info", {})

    async def test_registered_handler_forwards_structured_result(self):
        import anyio
        from contextlib import nullcontext
        from mcp import ClientSession
        from mcp.shared.memory import create_client_server_memory_streams

        async with self.service, create_client_server_memory_streams() as (client, server):
            with patch("mcp.server.stdio.stdio_server", return_value=nullcontext(server)):
                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(ghidra_lazy.serve, "se")
                    async with ClientSession(*client) as session:
                        with anyio.fail_after(10):
                            await session.initialize()
                            result = await session.call_tool("get_program_info", {})
                    tasks.cancel_scope.cancel()
        self.assertFalse(result.isError)
        self.assertEqual(result.structuredContent, {"name": "fixture"})
        self.backend.request.assert_called_once_with("GET", "program_info", {})

    async def test_schema_mismatch_stops_before_dispatch(self):
        self.tool.inputSchema = {}
        async with self.service:
            with self.assertRaisesRegex(RuntimeError, "schema mismatch"):
                await ghidra_lazy.forward("se", self.tool, {})
        self.backend.request.assert_not_called()

    async def test_no_replay_after_transport_error(self):
        from mcp import ClientSession
        async with self.service:
            with patch.object(ClientSession, "call_tool", side_effect=TimeoutError) as call:
                with self.assertRaisesRegex(RuntimeError, "after dispatch"):
                    await ghidra_lazy.forward("se", self.tool, {})
                call.assert_awaited_once()
