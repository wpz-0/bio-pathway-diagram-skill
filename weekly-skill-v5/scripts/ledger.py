"""Join evidence, semantic objects and rendered shapes. Always read the saved SVG back."""
import csv,json,re,math
from xml.etree import ElementTree as ET
from collections import Counter
from claims import keys
from diagram import KEY,KINDS,ramp
from evidence import sha,save

def tag(x):return x.tag.rsplit('}',1)[-1]
def normalize(x):
    return json.dumps(x,ensure_ascii=False) if isinstance(x,(dict,list)) else str(x) if x is not None else ''
def anchor(r):
    return ' '.join(str(x) for x in (r.get('file',''),('p.'+str(r['page'])) if r.get('page') else '',r.get('loc','')) if x)
def objects(s,report):
    for n in s.get('nodes',[]):
        row=n.get('row',0)
        band=s['bands'][row] if 0<=row<len(s.get('bands',[])) else ''
        yield dict(n,category='entity',compartment=band,statement=' '.join([n['label'],n.get('sub','')]).strip())
    for e in s.get('edges',[]):
        yield dict(e,category='interaction',statement=' '.join([e['from'],e['type'],e['to'],e.get('label','')]).strip())
    for c in s.get('changes',[]):
        yield dict(c,category='change',statement=c.get('reason',''))
    for c in s.get('claims',[]):
        yield dict(c,category='annotation',statement=c.get('note',''))
    for d in report.get('mapping',{}).get('observations',[]):
        yield dict(d,category='measurement',refs=s['chart']['refs'],statement=f"{d['x']} / {d['column']} = {d['raw']}")

def elements(svg,s,report):
    xml=ET.parse(svg).getroot()
    issues=report['issues']
    ids=[x.get('id') for x in xml.iter() if x.get('id')]
    idx={x.get('id'):x for x in xml.iter() if x.get('id')}
    if len(ids)!=len(idx):issues.append('duplicate ID in final SVG')
    for x in xml.iter():
        for key,value in x.attrib.items():
            for name in re.findall(r'url\(\s*["\x27]?#([^)"\x27\s]+)',value):
                if name not in idx:issues.append('missing SVG definition '+name)
            if key.endswith('href') and value.startswith('#') and value[1:] not in idx:
                issues.append('missing href '+value)
    if s.get('nodes') and not s.get('edit') and not s.get('custom'):
        keymap={g.get('data-key'):g for g in xml.iter() if g.get('data-key')}
        for k in report['mapping']['legend']:
            if k not in keymap:issues.append('legend missing '+k)
        for e in s.get('edges',[]):
            k=e['type'];g=idx.get(e['id']);lg=keymap.get(k)
            if g is None or lg is None:continue
            if (g.get('data-from'),g.get('data-to'),g.get('data-relation'))!=(e['from'],e['to'],k):
                issues.append('semantic metadata mismatch '+e['id'])
            _,head,col,dash,_=KEY[k]
            for item in (g,lg):
                counts=Counter(tag(c) for c in item)
                if counts['polygon']!={'both':2,'arrow':1}.get(head,0) or counts['line']!={'bar':1,'open':2}.get(head,0):
                    issues.append('wrong termination '+e['id'])
                path=next((x for x in item if tag(x)=='polyline'),None)
                if path is None or path.get('stroke')!=col or path.get('stroke-dasharray','')!=dash:
                    issues.append('wrong edge style '+e['id'])
            path=next((x for x in g if tag(x)=='polyline'),None)
            if path is not None:
                actual=[list(map(float,p.split(','))) for p in path.get('points').split()]
                if actual!=[list(p) for p in report['mapping']['routes'][e['id']]]:issues.append('route mismatch '+e['id'])
        for n in s['nodes']:
            k=n['kind']; g=idx.get(n['id'])
            if g is None or k not in keymap:continue
            for item in (g,keymap[k]):
                rect=next((x for x in item if tag(x)=='rect'),None)
                if rect is None or rect.get('fill')!=KINDS[k]:issues.append('wrong node color '+n['id'])
            visible=idx.get(n['id']+'-label')
            if visible is None or visible.text!=n['label']:issues.append('visible node text mismatch '+n['id'])
            if 'value' in n:
                strip=next((x for x in g if 'data-value' in x.attrib),None)
                if strip is None or strip.get('fill')!=ramp(s['scale'],n['value']):issues.append('data color mismatch '+n['id'])
    rows=[]
    for obj in objects(s,report):
        k=obj['category']
        ident=obj.get('target',obj.get('id'))
        if ident and ident not in idx and (k!='change' or obj.get('target')):issues.append('no SVG element '+ident)
        if k=='measurement' and ident in idx:
            mark=next((x for x in idx[ident] if tag(x) in ['circle','rect']),None)
            if mark is None or mark.get('fill')!=obj['color']:issues.append('series color mismatch '+ident)
            if idx[ident].get('data-record')!=str(obj['record']) or idx[ident].get('data-value')!=obj['raw']:
                issues.append('observation mapping mismatch '+ident)
        for key in keys(obj) or ['']:
            r=report['refs'].get(key,{})
            row=dict(category=k,id=obj.get('id'),svg_id=ident if ident in idx else '',statement=obj['statement'],
                     kind=obj.get('kind',obj.get('type')),compartment=obj.get('compartment'),basis=obj.get('basis'),
                     qualified=obj.get('uncertain'),context=obj.get('context',s.get('context')),note=obj.get('note'),
                     rationale=obj.get('interpretation'),value=obj.get('value'),record=obj.get('record',r.get('cell',{}).get('record')),
                     column=obj.get('column',r.get('cell',{}).get('column')),checked_id=r.get('checked_id'),
                     interval=obj.get('interval'),interval_columns=obj.get('interval_columns'),definition=obj.get('definition'),
                     source=key,locator=anchor(r),evidence=r.get('quote',r.get('observation',r.get('raw_value'))),
                     check=r.get('check',''),version=r.get('version'),sha256=r.get('sha256'))
            rows.append(row)
    return rows,dict(ids=ids,root=xml.get('viewBox'),tags=dict(Counter(tag(x) for x in xml.iter())),
                     data_colors=sorted({x.get('fill') for x in xml.iter() if x.get('fill','').startswith('#')}))

def write_ledger(svg,s,report,out):
    rows,report['svg_check']=elements(svg,s,report)
    if rows:
        with (out/'evidence.tsv').open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f,delimiter='\t')
            w.writerow(list(rows[0]))
            for row in rows:w.writerow([normalize(v).replace('\n',' ').replace('\t',' ') for v in row.values()])
        report['files']['evidence.tsv']=sha(out/'evidence.tsv')
    report['coverage']={'objects':dict(Counter(o['category'] for o in objects(s,report))),
                        'reference_rows':len(rows),'required_ids':s.get('required_ids',[]),
                        'unreferenced_sources':sorted(set(report['refs'])-{r['source'] for r in rows})}
    if s.get('nodes') and not s.get('edit'):
        names=s.get('names',{})
        legends={k:{'meaning':names.get(k,v[0]),'end':v[1],'stroke':v[2],'dash':v[3],'badge':v[4]}
                 for k,v in KEY.items() if k in report.get('mapping',{}).get('legend',[])}
        legends.update({k:{'meaning':names.get(k,k),'fill':v} for k,v in KINDS.items() if k in report.get('mapping',{}).get('legend',[])})
        if s.get('scale'):legends['scale']=s['scale']
        if 'uncertain' in report.get('mapping',{}).get('legend',[]):legends['uncertain']={'meaning':names.get('uncertain','Tentative claim'),'badge':'?'}
        save(out/'legend.json',legends);report['files']['legend.json']=sha(out/'legend.json')

def write_report(out,s,report):
    f=out/'figure-notes.md'
    lines=['# '+s.get('title',s.get('name','Revision')),'',s.get('caption',''),'',normalize(s.get('context','')),'']
    if s.get('main_result'):lines.extend([normalize(s['main_result']),''])
    for o in objects(s,report):
        if o['category'] not in ('interaction','change','annotation'):continue
        refs=', '.join(keys(o))
        note=o.get('interpretation') or o.get('note','')
        lines.append(f"- **{o['id']}** · {o['statement']} {'(tentative)' if o.get('uncertain') else ''} [{refs}] {note}")
    lines+=['','## Sources','']
    for k,r in report['refs'].items():
        lines+=['- **'+k+'** · '+anchor(r)+' · '+str(r.get('version',''))+' '+str(r.get('quote',r.get('observation',r.get('check',''))))]
    for k in ('history','uncertainty','missing_material','issues','human_confirmation'):
        val=report.get(k)
        if val:
            lines+=['','## '+k.replace('_',' ').capitalize(),'']+['- '+normalize(x) for x in (val if isinstance(val,list) else [val])]
    f.write_text('\n'.join(lines)+'\n','utf8')
    report['files'][f.name]=sha(f)
