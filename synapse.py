"""Local, project-scoped engineering checkpoints."""
import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing

MAX_BUNDLE = 8 * 1024 * 1024
MAX_ROWS = 128


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', value):
        raise ValueError('Invalid project or checkpoint ID')
    return value


def field(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > limit or '\x00' in value:
        raise ValueError('Invalid or oversized checkpoint text')


def entry(row):
    if not isinstance(row, dict) or set(row) != {'id', 'summary', 'source'}:
        raise ValueError('Invalid checkpoint fields')
    ident(row['id'])
    field(row['summary'], 4096)
    field(row['source'], 512)
    return row['id'], row['summary'], row['source']


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='Operator-selected local SQLite file')
    parser.add_argument('--project', required=True, type=ident)
    cmd = parser.add_subparsers(dest='command', required=True)
    add = cmd.add_parser('add')
    for flag in ['id', 'summary', 'source']:
        add.add_argument('--' + flag, required=True)
    cmd.add_parser('export')
    cmd.add_parser('import', help='Read validated JSON from stdin')
    try:
        a = parser.parse_args()
        pending = []
        if a.command == 'import':
            data = sys.stdin.buffer.read(MAX_BUNDLE + 1)
            if len(data) > MAX_BUNDLE:
                raise ValueError('Bundle exceeds size cap')
            bundle = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
            if (not isinstance(bundle, dict) or set(bundle) != {'format', 'project', 'checkpoints'}
                    or bundle['format'] != 'synapse.v1' or bundle['project'] != a.project
                    or not isinstance(bundle['checkpoints'], list) or len(bundle['checkpoints']) > MAX_ROWS):
                raise ValueError('Invalid bundle or project mismatch')
            pending = [entry(row) for row in bundle['checkpoints']]
            if len({row[0] for row in pending}) != len(pending):
                raise ValueError('Duplicate checkpoint ID in bundle')
        elif a.command == 'add':
            pending = [entry({'id': a.id, 'summary': a.summary, 'source': a.source})]
        with closing(sqlite3.connect(a.db, timeout=5)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE' if a.command != 'export' else 'BEGIN')
            db.execute('CREATE TABLE IF NOT EXISTS checkpoints (project TEXT NOT NULL, id TEXT NOT NULL, '
                       'summary TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(project,id))')
            if a.command == 'export':
                rows = [dict(zip(('id', 'summary', 'source'), row)) for row in db.execute(
                    'SELECT id,summary,source FROM checkpoints WHERE project=? ORDER BY id LIMIT ?',
                    (a.project, MAX_ROWS + 1))]
                if len(rows) > MAX_ROWS:
                    raise ValueError('Project exceeds checkpoint cap')
                for row in rows:
                    entry(row)
                print(json.dumps({'format': 'synapse.v1', 'project': a.project, 'checkpoints': rows},
                                 ensure_ascii=True))
            else:
                count, = db.execute('SELECT count(*) FROM checkpoints').fetchone()
                in_project, = db.execute('SELECT count(*) FROM checkpoints WHERE project=?',
                                         (a.project,)).fetchone()
                if in_project + len(pending) > MAX_ROWS or count + len(pending) > 2048:
                    raise ValueError('Checkpoint capacity exceeded')
                db.executemany('INSERT INTO checkpoints VALUES (?,?,?,?)',
                               [(a.project, *row) for row in pending])
        return 0
    except (ValueError, sqlite3.Error, RecursionError) as exc:
        if isinstance(exc, sqlite3.IntegrityError):
            print('Conflict: existing checkpoint ID; nothing imported', file=sys.stderr)
        elif isinstance(exc, sqlite3.Error):
            print('Database operation failed', file=sys.stderr)
        else:
            print('Rejected: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
