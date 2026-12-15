"""Summarize diagram topology, without inferring new biological links."""
from collections import defaultdict,deque
from claims import UNORDERED,keys

def review(s,issues):
    nodes={x['id'] for x in s['nodes']}
    edges={e['id']:e for e in s['edges']}
    incident=set()
    adj=defaultdict(list);incoming=defaultdict(list)
    excluded=[]
    for k,e in edges.items():
        u,v=e['from'],e['to']
        incident.update([u,v])
        if e['type'] in UNORDERED or e.get('directed') is False:
            excluded.append(k);continue
        adj[u].append((v,k));incoming[v].append(k)
    def path(start,end,strict):
        q=deque([(start,[])]);seen={start}
        while q:
            x,p=q.popleft()
            if x==end:return p
            for y,k in adj[x]:
                if y not in seen and not (strict and edges[k].get('uncertain')):
                    q.append((y,p+[k]));seen.add(y)
        return None
    def describe(ids):
        return dict(edge_ids=ids,tentative=[k for k in ids if edges[k].get('uncertain')],
                    refs=sorted(set(r for k in ids for r in keys(edges[k]))))
    loops={}
    for x in sorted(nodes):
        for y,k in adj[x]:
            for strict in (True,False):
                back=path(y,x,strict)
                if back is not None:
                    ids=[k]+back
                    loops.setdefault(tuple(sorted(ids)),describe(ids))
    requirements=[]
    for target in s.get('required_paths',[]):
        u,v=target['from'],target['to']
        p=path(u,v,target.get('exclude_uncertain',False)) if u in nodes and v in nodes and u!=v else None
        if not p:issues.append(f'no qualifying directed path {u} to {v}; check sources before changing the diagram')
        requirements.append(dict(request=target,witness=describe(p) if p else None))
    pairs=defaultdict(list)
    for e in edges.values():
        pairs[e['from'],e['to'],str(e.get('context',''))].append(e)
    for group in pairs.values():
        if {'activate','inhibit'}<={e['type'] for e in group} and not all(e.get('interpretation') for e in group):
            issues.append('opposite signs in same context, preserve both observations with interpretations: '+str([e['id'] for e in group]))
    return dict(directed_cycle_witnesses=list(loops.values()),excluded_from_direction=excluded,
        isolated=sorted(nodes-incident),required_paths=requirements,
        branches={x:describe([k for _,k in adj[x]]) for x in sorted(nodes) if len({v for v,k in adj[x]})>1},
        convergence={x:describe(incoming[x]) for x in sorted(nodes) if len({edges[k]['from'] for k in incoming[x]})>1})
