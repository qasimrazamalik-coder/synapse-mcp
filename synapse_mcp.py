"""Read-only MCP view of one operator-approved SYNAPSE export."""
import argparse
import json
import os
import stat
from pathlib import Path
from typing import Literal

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from synapse import MAX_BUNDLE, MAX_ROWS, entry, ident, unique


class Overview(BaseModel):
    count: int
    freshness: Literal["startup_snapshot"] = "startup_snapshot"


class CheckpointIDs(BaseModel):
    checkpoint_ids: list[str]
    freshness: Literal["startup_snapshot"] = "startup_snapshot"


def load_ids(path, project):
    # Nonblocking open avoids waiting on a FIFO. Reject all non-regular files.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as snapshot:
        info = os.fstat(snapshot.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BUNDLE:
            raise ValueError("not a bounded regular file")
        data = snapshot.read(MAX_BUNDLE + 1)
    if len(data) > MAX_BUNDLE:
        raise ValueError("bundle exceeds size cap")
    bundle = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    if (not isinstance(bundle, dict) or set(bundle) != {"format", "project", "checkpoints"}
            or bundle["format"] != "synapse.v1" or bundle["project"] != project
            or not isinstance(bundle["checkpoints"], list) or len(bundle["checkpoints"]) > MAX_ROWS):
        raise ValueError("invalid bundle")
    ids = sorted(entry(row)[0] for row in bundle["checkpoints"])
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate checkpoint ID")
    return tuple(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--snapshot", required=True, type=Path)
    args = parser.parse_args()
    try:
        ids = load_ids(args.snapshot, ident(args.project))
    except (OSError, ValueError, RecursionError):
        parser.exit(2, "synapse-mcp: invalid or unavailable approved snapshot\n")

    server = MCPServer("synapse")
    annotations = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                  idempotent_hint=True, open_world_hint=False)

    @server.tool(annotations=annotations)
    def snapshot_overview() -> Overview:
        """Count checkpoints in one approved project snapshot without disclosing their content."""
        return Overview(count=len(ids))

    @server.tool(annotations=annotations)
    def list_checkpoint_ids() -> CheckpointIDs:
        """Return sorted untrusted checkpoint identifiers from the approved startup snapshot."""
        return CheckpointIDs(checkpoint_ids=list(ids))

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
