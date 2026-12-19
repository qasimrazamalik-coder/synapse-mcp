# SYNAPSE · Local engineering checkpoints

Keep small, durable notes scoped by project, with a source reference on each note. Export a project as portable JSON and import it into another local store without partial writes. This is a Python CLI, not yet an MCP server.

## Quick start

Requires Python 3.10+ with the standard SQLite module; no pip packages or network access.

```sh
python3 synapse.py --db project.sqlite --project demo add --id first --summary "Synthetic QA checkpoint" --source "fixture:qa-1"
python3 synapse.py --db project.sqlite --project demo export > demo.json
python3 synapse.py --db copy.sqlite --project demo import < demo.json
python3 synapse.py --db copy.sqlite --project demo export
python3 -m unittest -v
```

Import accepts UTF-8 JSON with `format: "synapse.v1"`, matching `project`, and `checkpoints` entries containing exactly `id`, `summary` and `source`. A conflicting ID rejects the whole import, even if its contents match. IDs are 1–64 lowercase ASCII letters, digits, underscores or hyphens, starting with a letter or digit. Limits: 8 MiB of input per import, 4 KiB per summary, 512 bytes per source, 128 checkpoints per project, and 2,048 per database. SQLite transactions serialize writes; this is not a byte quota on SQLite files.

## Trust boundary

Sources are assertions supplied by the caller, not verified links or signatures. The tool neither follows source references nor executes checkpoint text. Project selection filters cooperating local callers; it is not authentication or a boundary against a process with database access. Use a trusted local directory and restrictive file permissions. Database and exported files are plaintext; do not put secrets or private transcripts into checkpoints. The CLI does not accept untrusted SQLite files as portable imports; transfer validated JSON instead. Write exports to a new file so shell redirection cannot overwrite your database or truncate a good backup. No automatic retention, background indexing, synchronization, or hosted services.

## Status and license

Early developer version. Six end-to-end CLI tests cover independent-process
round trips, project filtering, import rollback, malformed input and limits.
Local verification used Linux and Python 3.12. No MCP transport or registry
release is included. Source is distributed under the [MIT license](LICENSE).
