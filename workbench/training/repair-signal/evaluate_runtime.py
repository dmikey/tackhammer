"""Independent runtime probes. Run from workbench with PYTHONPATH=."""
import subprocess,hashlib
from collections import Counter
from pathlib import Path
from repair_signal import predict, weights
sql="import sqlite3; c=sqlite3.connect(':memory:');c.execute('CREATE TABLE items(code TEXT UNIQUE)');"
examples=[
 ('python3','schema',sql+"c.execute('UPDATE items SET label=2')",sql+"c.execute('UPDATE items SET code=2')"),
 ('python3','constraint',sql+"c.executemany('INSERT INTO items VALUES (?)',[('q',),('q',)])",sql+"c.executemany('INSERT INTO items VALUES (?)',[('q',),('r',)])"),
 ('python3','sqlparams',sql+"c.execute('INSERT INTO items VALUES (?)',('a','b'))",sql+"c.execute('INSERT INTO items VALUES (?)',('a',))"),
 ('python3','syntax','for row in range(2)\n print(row)','for row in range(2):\n print(row)'),
 ('python3','shape','from pathlib import Path;Path.cwd().filename','from pathlib import Path;Path.cwd().name'),
 ('python3','bounds','"hello".split("@")[1]','"hello".split("@")[0]'),
 ('node','encoding','JSON.parse("{ invalid }")','JSON.parse("{}")'),
 ('node','shape','[1].find(v=>v===9).cost','[{cost:3}].find(v=>v.cost===3).cost'),
 ('node','binding','const now = new Clock()','const now = new Date()'),
 ('node','argument','require("node:path").join(123,"test")','require("node:path").join("123","test")'),
 ('ruby','argument','"abc".gsub()','"abc".gsub("a","z")'),
 ('ruby','bounds','[].fetch(-1)','[].fetch(-1,nil)'),
 ('bash','syntax','case x in x) echo yes ;;','case x in x) echo yes ;; esac'),
 ('bash','', 'exit 127','exit 0'),
 ('python3','','raise TimeoutError("peer disconnected")','pass'),
 ('python3','','assert 4==7, "wrong score"','assert 4==4')]
print('Frozen weights',hashlib.sha256(Path('repair-signal.json').read_bytes()).hexdigest())
counts=Counter()
for runtime,label,before,after in examples:
 def run(text):
    return subprocess.run([runtime,'-c' if runtime in ('bash','python3') else '-e',text],capture_output=True,text=True,timeout=5)
 failure=run(before)
 assert failure.returncode and run(after).returncode==0
 hint=predict(failure.stderr,weights())
 counts['correct' if label and label==hint else 'correct silence' if not hint and not label else 'abstained' if not hint else 'incorrect']+=1
 print(runtime,label or 'other',hint or 'none')
print(counts)
