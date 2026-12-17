"""Check the complete miniature repair path on synthetic source, using a packaged runtime."""
import ast
import os
from pathlib import Path
import engine
from adapter_probe import CASES
from swe_agent import MediumPolicy, specialist_scope

def examples():
    yield from CASES
    for name, expr in zip(['cars','bins','parcels','windows2','leaves','units'],
                          ['{} == token','{} is None','{} in queue','{} != origin','isinstance({}, str)','{} < maximum']):
        value=expr.format(name+'[0]')
        yield 'empty','if '+value+':','if '+name+' and '+value+':',f'Avoid an IndexError for empty {name}.'

if __name__=='__main__':
    engine.HOME=Path(os.environ['rt'])
    for scope,line,expected,goal in examples():
        policy=MediumPolicy()
        route=specialist_scope(line,goal)
        result=policy.specialist_retry(route,line,goal) if route else None
        suffix=' pass' if line.endswith(':') else ''
        good=bool(result and route==scope and ast.dump(ast.parse(result+suffix))==ast.dump(ast.parse(expected+suffix)))
        print(scope,good,[r['adapter'] for r in policy.metrics],result)
