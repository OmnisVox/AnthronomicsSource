"""Create a consistent SQLite staging snapshot; never touches the source database."""
import argparse
import sqlite3
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('source',type=Path);p.add_argument('destination',type=Path)
a=p.parse_args()
if a.destination.exists():raise SystemExit('Destination already exists')
with sqlite3.connect(a.source) as src, sqlite3.connect(a.destination) as dest:src.backup(dest)
with sqlite3.connect(a.destination) as con:
 if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Backup integrity failed')
 print('Snapshot complete:',con.execute('SELECT count(*) FROM jobs').fetchone()[0],'job records')
