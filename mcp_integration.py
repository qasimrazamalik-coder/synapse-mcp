"""Optional integration suite: python -m unittest -v mcp_integration."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent


class StdioIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_export_discovery_scope_and_snapshot(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            db, snap = work / "store.db", work / "snapshot.json"
            for project, key in [("demo", "z"), ("demo", "a"), ("other", "hidden")]:
                subprocess.run([sys.executable, str(ROOT / "synapse.py"), "--db", str(db),
                                "--project", project, "add", "--id", key, "--summary",
                                "PRIVATE-SUMMARY", "--source", "PRIVATE-SOURCE"], check=True)
            snap.write_bytes(subprocess.check_output([
                sys.executable, str(ROOT / "synapse.py"), "--db", str(db),
                "--project", "demo", "export"]))
            params = StdioServerParameters(command=sys.executable, args=[
                str(ROOT / "synapse_mcp.py"), "--snapshot", str(snap), "--project", "demo"])
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    snap.unlink()
                    tools = (await session.list_tools()).tools
                    self.assertEqual({t.name for t in tools}, {"snapshot_overview", "list_checkpoint_ids"})
                    self.assertTrue(all(t.annotations.read_only_hint for t in tools))
                    a = await session.call_tool("snapshot_overview", {})
                    b = await session.call_tool("list_checkpoint_ids", {})
                    self.assertFalse(a.is_error)
                    self.assertFalse(b.is_error)
                    self.assertEqual(a.structured_content, {"count": 2, "freshness": "startup_snapshot"})
                    self.assertEqual(b.structured_content, {"checkpoint_ids": ["a", "z"], "freshness": "startup_snapshot"})
                    self.assertNotIn("PRIVATE-", b.model_dump_json())

    def test_rejected_startup_inputs(self):
        with tempfile.TemporaryDirectory() as work:
            snap = Path(work) / "snapshot.json"
            for payload in (b"not json", b" " * (8 * 1024 * 1024 + 1),
                            json.dumps({"format": "synapse.v1", "project": "other",
                                        "checkpoints": []}).encode()):
                snap.write_bytes(payload)
                result = subprocess.run([sys.executable, str(ROOT / "synapse_mcp.py"),
                                         "--snapshot", str(snap), "--project", "demo"],
                                        capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(str(snap).encode(), result.stderr)

    def test_rejects_symlink_and_fifo(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "valid.json"
            source.write_text(json.dumps({"format": "synapse.v1", "project": "demo",
                                          "checkpoints": []}), encoding="utf-8")
            alias = work / "link.json"
            alias.symlink_to(source)
            fifo = work / "fifo.json"
            os.mkfifo(fifo)
            for path in (alias, fifo):
                with self.subTest(path=path.name):
                    result = subprocess.run([sys.executable, str(ROOT / "synapse_mcp.py"),
                                             "--snapshot", str(path), "--project", "demo"],
                                            capture_output=True, timeout=15)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(str(path).encode(), result.stderr)
