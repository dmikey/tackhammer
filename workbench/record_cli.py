"""Compile a reviewed single-collection schema to a dependency-free Node CLI."""
import json
import re


def schema(reviewer, goal):
    if reviewer is None:
        return
    reviewer.report('Checking whether one local record collection covers the request')
    raw = reviewer.ask(
        'Design a data schema only if a single persistent collection with add, list, search, update and delete '
        'in a Node command line app fully satisfies the brief. For web, server, GUI, multiple collections, '
        'specific libraries, single-file constraints or additional features return {}. Otherwise output only '
        'a JSON object with key "fields" containing 2 to 8 unique simple field names (strings, snake_case, '
        'most important first). No id, metadata, code or examples.',dict(goal=goal[:400]),140)
    try:
        data=json.loads(raw.removeprefix('```json').removesuffix('```'))
    except ValueError:
        return
    if not isinstance(data,dict) or set(data)!={'fields'}:
        return
    fields=data['fields']
    if not isinstance(fields,list) or not 2<=len(fields)<=8:
        return
    if not all(isinstance(k,str) and re.fullmatch('[a-z][a-z0-9_]{0,30}',k)
               and k not in ('id','prototype','constructor') for k in fields):
        return
    if len(set(fields))==len(fields):
        return fields


def build(fields):
    return {name:body.encode() for name,body in {
        'package.json':json.dumps(dict(private=True,type='commonjs',scripts=dict(start='node .',test='node --test')),indent=2)+'\n',
        'fields.json':json.dumps(fields)+'\n','store.js':STORE,'index.js':ENTRY,'index.test.js':TEST
    }.items()}


STORE=r"""const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const file = path.resolve('records.json');

function read() {
  if (!fs.existsSync(file)) return [];
  const rows = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!Array.isArray(rows)) throw new Error('Invalid records file');
  return rows;
}

function change(apply) {
  const lock = file + '.lock';
  const temp = file + '.' + randomUUID();
  const handle = fs.openSync(lock, 'wx', 0o600);
  try {
    const rows = read();
    const result = apply(rows);
    fs.writeFileSync(temp, JSON.stringify(rows, null, 2), { flag: 'wx', mode: 0o600 });
    fs.renameSync(temp, file);
    return result;
  } finally {
    fs.closeSync(handle);
    fs.rmSync(lock);
    fs.rmSync(temp, { force: true });
  }
}

module.exports = { read, change };
"""

ENTRY=r"""const { randomUUID } = require('node:crypto');
const { read, change } = require('./store');
const fields = require('./fields.json');

function run(command, args) {
  if (!command || command === '--help') {
    console.log('Run node . followed by a command. Quote values containing spaces.');
    console.log('add ' + fields.map(f => '<' + f + '>').join(' '));
    console.log('list | search <text> | update <id> <field> <value> | delete <id>');
    return;
  }
  if (command === 'list' && !args.length) return read();
  if (command === 'search' && args.length) {
    const term = args.join(' ').toLowerCase();
    return read().filter(r => fields.some(f => r[f].toLowerCase().includes(term)));
  }
  if (command === 'add') {
    if (args.length !== fields.length || args.some(v => !v.trim())) {
      throw new Error('Provide one value for each field: ' + fields.join(', '));
    }
    const row = { id: randomUUID() };
    fields.forEach((f, i) => { row[f] = args[i]; });
    return change(rows => { rows.push(row); return row; });
  }
  const [id, field, value] = args;
  if ((command === 'delete' && args.length === 1) ||
      (command === 'update' && args.length === 3 && fields.includes(field) && value.trim())) {
    return change(rows => {
      const i = rows.findIndex(r => r.id === id);
      if (i < 0) throw new Error('Unknown record');
      if (command === 'delete') return rows.splice(i, 1)[0];
      rows[i][field] = value;
      return rows[i];
    });
  }
  throw new Error('Invalid command or arguments. Run node . --help');
}

try {
  const result = run(process.argv[2], process.argv.slice(3));
  if (result !== undefined) console.log(JSON.stringify(result, null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
"""

TEST=r"""const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const fields = require('./fields.json');

test('separate processes preserve edits and reject invalid operations', t => {
  const cwd = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'records-'));
  t.after(() => fs.rmSync(cwd, { recursive: true, force: true }));
  const invoke = (...args) => spawnSync(process.execPath, [require.resolve('./index'), ...args],
    { cwd, encoding: 'utf8', timeout: 3000 });
  function run(...args) {
    const result = invoke(...args);
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  }
  assert.equal(invoke().status, 0);
  assert.deepEqual(run('list'), []);
  const values = fields.map(f => 'sample ' + f);
  const row = run('add', ...values);
  assert.ok(row.id);
  fields.forEach((key, i) => assert.equal(row[key], values[i]));
  assert.deepEqual(run('list'), [row]);
  assert.deepEqual(run('search', 'SAMPLE'), [row]);
  assert.equal(invoke('delete', 'missing').status, 1);
  assert.equal(invoke('update', row.id, 'id', 'bad').status, 1);
  run('update', row.id, fields[0], 'new value');
  assert.equal(run('list')[0][fields[0]], 'new value');
  run('delete', row.id);
  assert.deepEqual(run('list'), []);
});
"""
