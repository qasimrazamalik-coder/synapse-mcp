import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).with_name('synapse.py')


def bundle(*ids, project='alpha'):
    return json.dumps({'format': 'synapse.v1', 'project': project, 'checkpoints': [
        {'id': i, 'summary': 'Synthetic checkpoint', 'source': 'fixture:1'} for i in ids
    ]}).encode()


class CLIContract(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def invoke(self, *args, project='alpha', db='primary', data=None, expected=0):
        result = subprocess.run([sys.executable, str(CLI), '--db', str(self.root / db),
                                 '--project', project, *args], input=data, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout

    def test_round_trip_and_provenance(self):
        self.invoke('add', '--id', 'first', '--summary', 'Synthetic checkpoint', '--source', 'fixture:1')
        encoded = self.invoke('export')
        self.assertEqual(json.loads(encoded), json.loads(bundle('first')))
        self.invoke('import', db='second', data=encoded)
        self.assertEqual(self.invoke('export', db='second'), encoded)

    def test_scope_and_bundle_mismatch(self):
        self.invoke('import', data=bundle('first'))
        self.invoke('import', data=bundle('other'), project='beta', expected=2)
        self.assertEqual(json.loads(self.invoke('export', project='beta'))['checkpoints'], [])
        self.invoke('import', data=bundle('first', project='beta'), project='beta')

    def test_conflict_rolls_back_prior_insert(self):
        self.invoke('import', data=bundle('existing'))
        self.invoke('import', data=bundle('new', 'existing'), expected=2)
        self.assertEqual(json.loads(self.invoke('export')), json.loads(bundle('existing')))

    def test_invalid_input(self):
        for data in [b'not JSON', b'{"format":1,"format":2}', bundle('x','x'), bundle('../bad'),
                     b' ' * (8 * 1024 * 1024 + 1)]:
            with self.subTest(length=len(data)):
                self.invoke('import', data=data, expected=2)
        self.invoke('add', '--id', 'x', '--summary', 'é' * 2049, '--source', 'a', expected=2)
        self.assertFalse((self.root / 'primary').exists())

    def test_project_capacity(self):
        self.invoke('import', data=bundle(*(f'item{i}' for i in range(128))))
        self.invoke('import', data=bundle('overflow'), expected=2)
        self.assertEqual(len(json.loads(self.invoke('export'))['checkpoints']), 128)

    def test_database_capacity(self):
        self.invoke('export')
        with sqlite3.connect(self.root / 'primary') as db:
            db.executemany('INSERT INTO checkpoints VALUES (?,?,?,?)',
                           [(f'project{i//128}', f'item{i%128}', 'Synthetic', 'fixture:1')
                            for i in range(2048)])
        self.invoke('import', data=bundle('overflow'), expected=2)
        self.assertEqual(json.loads(self.invoke('export'))['checkpoints'], [])


if __name__ == '__main__':
    unittest.main()
