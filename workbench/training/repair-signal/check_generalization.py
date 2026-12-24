from repair_signal import predict,weights
import subprocess
cases=[
('node','binding','console.log(unknownTotal + 7)','console.log(7 + 7)'),
('node','shape','const a=null; console.log(a.cost)','const a={cost:40}; console.log(a.cost)'),
('node','bounds','new DataView(new ArrayBuffer(8)).getInt32(6)','new DataView(new ArrayBuffer(8)).getInt32(4)'),
('node','syntax','class A {get size(x){return x}}','class A {get size(){return 1}}'),
('node','encoding','JSON.parse("true trailing")','JSON.parse("true")'),
('python3','argument','divmod(10)','divmod(10,2)'),
('python3','shape','None.upper()',"'hi'.upper()"),
('python3','bounds','bytes(10)[12]','bytes(10)[9]'),
('python3','binding','def f():\n x+=1\nf()','def f():\n x=0\n x+=1\nf()'),
('ruby','binding','puts unknown_rate','unknown_rate=70;puts unknown_rate'),
('ruby','argument','def pick(a,b);a+b;end;pick(1)','def pick(a,b);a+b;end;pick(1,2)'),
('ruby','syntax','def calc;3','def calc;3;end'),
('bash','syntax','for x in a; do echo "$x"','for x in a; do echo "$x";done'),
('bash','binding','set -u; echo "$absent_value"','set -u; absent_value=1; echo "$absent_value"')]
for bin,kind,bad,good in cases:
 def run(cmd):return subprocess.run([bin,'-e' if bin in ['ruby','node'] else '-c',cmd],capture_output=True,text=True)
 r=run(bad)
 assert r.returncode and not run(good).returncode
 print(bin,kind,predict(r.stderr,weights()) or 'abstain')
