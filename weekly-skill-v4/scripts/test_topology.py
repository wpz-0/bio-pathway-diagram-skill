from topology import review
from pathlib import Path
import json,copy
s=json.loads((Path(__file__).resolve().parents[1]/'examples/spec.json').read_text('utf8'))
a=[];r=review(s,a)
assert not a and r['directed_cycle_witnesses'][0]['tentative']==['e5']
assert set(r['excluded_from_direction'])=={'e1','e6'} and 'S' in r['branches']
s['required_paths']=[{'from':'S','to':'R','exclude_uncertain':True},{'from':'K','to':'Y'},{'from':'R','to':'G'}]
r=review(s,a)
assert len(a)==2 and r['required_paths'][2]['witness']['edge_ids']==['e2','e3','e4']
s['edges'].append(dict(s['edges'][1],id='inverse',type='inhibit'))
review(s,a)
assert 'opposite signs' in a[-1]
print('cycle, branch, uncertain, undirected, conflict and missing path checks OK')
