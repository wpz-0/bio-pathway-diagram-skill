"""Conservative local contradiction screens. Content interpretation remains with the agent."""
import re,math
from collections import defaultdict

RULES={
 'phosphorylate':r'\bphosphorylat(?:es?|ed|ion)\b|(?<!去)磷酸化',
 'ubiquitinate':r'\bubiquitinat(?:es?|ed|ion)\b|泛素化',
 'inhibit':r'\b(?:inhibit|suppress|repress|block|downregulate|attenuate|decrease)(?:s|ed|d|ing)?\b|抑制|阻断|下调',
 'express':r'\b(?:promotes? expression|transcribes?|induces? (?:the )?(?:transcription|expression))\b|促进表达|诱导转录',
 'activate':r'\b(?:activat(?:e[sd]?|ing)|stimulates?|upregulates?|promotes?|enhances?|induces?)\b|激活|上调|促进',
 'bind':r'\b(?:binds?|bound to)\b|结合',
 'transport':r'\b(?:translocat\w+|transports?|moves? (?:from|into))\b|易位|转运',
 'recruit':r'\brecruit(?:s|ed|ing)?\b|募集|招募',
 'associate':r'\b(?:associat(?:e[sd]?|ion)|correlat(?:e[sd]?|ion))\b|相关|关联'}
NEG=r'\b(?:did not|does not|do not|not significantly|failed to|no evidence|cannot|independent of|unaffected by|neither)\b|无法证明|不影响|未显著|不激活|不抑制|没有证据'
HEDGE=r'\b(?:may|might|possibly|hypothesi[sz]\w*|proposed|putative|speculative|predicted|could)\b|推测|假说|可能|尚待'
AMBIG=r'\b(?:direction (?:is )?(?:unclear|unknown|unresolved)|undirected|correlation only)\b|方向未明|方向不明|仅相关'
UNORDERED={'associate','unknown','bind','reversible'}
def many(x):
    return x if isinstance(x,list) else [x] if x is not None else []
def keys(x):
    return many(x.get('refs'))
def word(s):
    return r'(?<![A-Za-z0-9_])'+re.escape(s)+r'(?![A-Za-z0-9_])'
def positions(node,q):
    for name in sorted([node['label']]+many(node.get('aliases'))+[node['id']],key=len,reverse=True):
        if not name:continue
        matches=list(re.finditer(word(name),q,0 if len(name)<4 else re.I))
        if matches:return matches
    return []
def screen(q,a,b,kind):
    notes=[]
    if re.search(NEG,q,re.I):notes.append('negation or null result, check scope')
    if re.search(AMBIG,q,re.I) and kind not in UNORDERED:notes.append('source leaves direction open')
    left,right=positions(a,q),positions(b,q)
    if len(left)!=1 or len(right)!=1 or a['id']==b['id']:return notes
    x,y=left[0],right[0]
    if x.start()==y.start():return notes
    first,last=sorted([x,y],key=lambda v:v.start())
    mid=q[first.end():last.start()]
    if len(mid)>100 or re.search(r'[.;:。；]',mid):return notes
    matched=[k for k,p in RULES.items() if re.search(p,mid,re.I)]
    if 'express' in matched and 'activate' in matched:matched.remove('activate')
    if len(matched)!=1:return notes
    verb=matched[0]
    if verb!=kind and kind not in {'regulate','unknown','flow','modify','associate','reversible'}:
        notes.append(f'check sign or action, wording suggests {verb} instead of {kind}')
    if verb not in UNORDERED and kind not in UNORDERED:
        passive=bool(re.search(r'\bby\b|被|受.+作用',mid,re.I))
        if (x.start()>y.start())!=passive:notes.append('check subject, object and direction')
    return notes

def review(s,issues):
    refs=s.get('refs',{})
    nodes={n['id']:n for n in s.get('nodes',[])}
    edges=s.get('edges',[])
    evidence=lambda o:[refs[k] for k in keys(o) if k in refs]
    available={*nodes,*(e['id'] for e in edges),*(c['id'] for c in s.get('changes',[])),*(c['id'] for c in s.get('claims',[]))}
    for k in s.get('required_ids',[]):
        if k not in available:issues.append('missing required object '+k)
    same=defaultdict(list)
    for n in nodes.values():
        i=n['id']
        same[(n['label'],n['kind'],n.get('sub',''),n.get('row'))].append(i)
        if n.get('transmembrane') and n.get('row') not in s.get('membranes',[]):
            issues.append(i+' transmembrane object off membrane')
        if 'value' in n and not any(r.get('cell') or r.get('data') or (r.get('quote') and str(n['value']) in r['quote']) or (r.get('visual') and r.get('observation')) for r in evidence(n)):
            issues.append(i+' untraced value, supply cell or explicit measurement evidence')
        if 'value' in n and n['value'] is not None and not math.isfinite(n['value']):issues.append(i+' nonfinite value')
    for ids in same.values():
        if len(ids)>1:issues.append('indistinguishable labels in one row '+str(ids)+' add visible states')
    seen=set()
    reviews=[]
    for e in edges:
        i=e['id']; kind=e['type']
        a,b=nodes[e['from']],nodes[e['to']]
        pair=[a['id'],b['id']]
        if kind in UNORDERED:pair.sort()
        key=(*pair,kind,e.get('label',''))
        if key in seen:issues.append(i+' duplicate interaction, merge refs or distinguish context')
        seen.add(key)
        if e.get('directed') is False and kind not in UNORDERED:issues.append(i+' directed symbol contradicts directed=false')
        if kind=='transport' and a.get('row')==b.get('row') and s.get('bands') and not e.get('note'):
            issues.append(i+' show transport destination or explain within-compartment movement')
        if kind=='transport' and a.get('accession') and b.get('accession') and a['accession']!=b['accession']:
            issues.append(i+' different accession across transport')
        if e.get('basis') in ['hypothesis','inferred','model'] and not e.get('uncertain'):
            issues.append(i+' mark inference explicitly with uncertain=true')
        qs=[r['quote'] for r in evidence(e) if r.get('quote')]
        alerts=[]
        for q in qs:alerts.extend(screen(q,a,b,kind))
        if qs and all(re.search(HEDGE,q,re.I) for q in qs) and not e.get('uncertain') and kind!='unknown':
            alerts.append('hedged support, preserve qualification')
        if alerts:
            alerts=list(dict.fromkeys(alerts))
            reviews.append(dict(id=i,alerts=alerts,interpretation=e.get('interpretation')))
            if not e.get('interpretation'):issues.append(i+' '+', '.join(alerts))
    return reviews
