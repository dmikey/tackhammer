"""Dependency-free console projects. User output is data, never shell syntax."""
import json
import re

REQUEST = re.compile(
    r"(?:create|make|write|build|generate|initialize|scaffold|start|set up) (?:me )?"
    r"(?:(?:an?|new|simple|basic|small|tiny|hello[ ,]+world|console|starter) )*"
    r"(?P<runtime>node(?:[ .]?js)?|javascript|python|ruby|golang|go|elixir|rust) "
    r"(?:console |cli |command[ -]line )?(?:app(?:lication)?|project|cli|script|program|starter|demo)"
    r"(?: here| in (?:this|the current) (?:folder|directory))?"
    r"(?:,? (?:that |which |to )?(?:says?|prints?(?: out)?|logs?|outputs?|displays?) "
    r"(?P<message>[^\r\n]{1,160}?))?(?:,? (?:and|then) (?:run|test) it)?", re.I)


def match(prompt):
    found = REQUEST.fullmatch(prompt.rstrip('?. ') if re.search(r'(?i)\b(?:says?|prints?|outputs?|displays?|logs?) ',prompt) else prompt.rstrip('?.! '))
    if found and found["runtime"].lower()=="rust" and not found["message"]:return
    if found and not re.search(r"(?i)\b(?:plan only|example only|dry run|do not|never|don['’]t)\b", prompt):
        return found


def project(prompt):
    found = match(prompt)
    if not found:
        raise ValueError('Please specify a console project and output.')
    runtime = found['runtime'].lower()
    message = (found['message'] or 'Hello, world!').strip()
    if message[:1] in ('"', "'", '“', '‘') and message[-1:] in ('"', "'", '”', '’'):
        message = message[1:-1]
    if not message:
        raise ValueError('Please supply a nonempty message.')
    if runtime == 'python':
        files = {'pyproject.toml': b'[project]\nname = "console-app"\nversion = "1.0.0"\n',
                 'main.py': f'def main():\n    print({message!r})\n\n\nif __name__ == "__main__":\n    main()\n'.encode(),
                 'test_main.py': f'from main import main\n\n\ndef test_output(capsys):\n    main()\n    assert capsys.readouterr().out.rstrip() == {message!r}\n'.encode()}
        return runtime, 'python3 main.py', files, message
    literal = json.dumps(message, ensure_ascii=False)
    if runtime in ('go','golang'):
        files = {'go.mod': b'module example.com/console\n\ngo 1.22\n',
                 'main.go': ('package main\n\nimport "fmt"\n\nfunc greeting() string {\n\treturn '+literal+'\n}\n\nfunc main() {\n\tfmt.Println(greeting())\n}\n').encode(),
                 'main_test.go': ('package main\n\nimport "testing"\n\nfunc TestGreeting(t *testing.T) {\n\tif greeting() != '+literal+' {\n\t\tt.Fatal(greeting())\n\t}\n}\n').encode()}
        return 'go', 'go run .', files, message
    if runtime == 'rust':
        files = {'Cargo.toml': b'[package]\nname = "console-app"\nversion = "0.1.0"\nedition = "2021"\n',
                 'src/main.rs': ('fn greeting() -> &\'static str {\n    '+literal+'\n}\n\nfn main() {\n    println!("{}", greeting());\n}\n\n#[test]\nfn prints_message() {\n    assert_eq!(greeting(), '+literal+');\n}\n').encode()}
        return runtime, 'cargo run --quiet', files, message
    if runtime == 'elixir':
        literal = literal.replace('#{', '\\#{')
        files = {'mix.exs': b'defmodule Console.MixProject do\n  use Mix.Project\n\n  def project do\n    [app: :console_app, version: "0.1.0"]\n  end\nend\n',
                 'lib/console.ex': ('defmodule Console do\n  def greeting, do: '+literal+'\nend\n').encode(),
                 'main.exs': b'IO.puts(Console.greeting())\n',
                 'test/test_helper.exs': b'ExUnit.start()\n',
                 'test/console_test.exs': ('defmodule ConsoleTest do\n  use ExUnit.Case\n\n  test "greeting" do\n    assert Console.greeting() == '+literal+'\n  end\nend\n').encode()}
        return runtime, 'mix run main.exs', files, message
    if runtime == 'ruby':
        literal = message.replace('\\','\\\\').replace("'", "\\'")
        return runtime, 'ruby main.rb', {'main.rb':f"puts '{literal}'\n".encode()}, message
    package = dict(name='console-app',version='1.0.0',private=True,main='index.js',
                   scripts={'start':'node index.js','test':'node --test'})
    literal = json.dumps(message)
    files = {
        'package.json': (json.dumps(package, indent=2)+'\n').encode(),
        'index.js': f'console.log({literal});\n'.encode(),
        'index.test.js': ("""const test = require('node:test');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');

test('prints the requested message', () => {
  const output = execFileSync(process.execPath, [require.resolve('./index.js')], { encoding: 'utf8' });
""" + f"  assert.equal(output.trimEnd(), {literal});\n" + "});\n").encode()
    }
    return 'javascript', 'node index.js', files, message
