from repair_bench import evaluate,json
cases=[
 ('last','last() { echo "$1"; }','Print just the final argument, keeping any spaces. At least one argument is provided.','last a b; last "c d"; last a b "x y"','b\nc d\nx y'),
 ('maxval','maxval() { if [ "$1" -lt "$2" ]; then echo "$1"; else echo "$2"; fi; }','Return the larger of two signed integers.','maxval -4 -5; maxval 1 2; maxval 7 7','-4\n2\n7'),
 ('suffix','suffix() { echo "${1#*.}"; }','Return just the final extension after the last period in a filename.','suffix file.js; suffix a.test.py; suffix bundle.tar.gz','js\npy\ngz'),
 ('triple','triple() { echo $(( $1 + 3 )); }','Triple the input integer.','triple 2; triple 0; triple -1','6\n0\n-3')]
for case in cases:
    try: row=evaluate(case)
    except Exception as error: row=dict(name=case[0],passed=False,error=str(error))
    print(json.dumps(row),flush=True)
