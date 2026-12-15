"""Run the same synthetic probes on this skill or another local release with --scripts."""
import argparse,copy,json,pathlib,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--scripts',type=Path,default=Path(__file__).resolve().parent)
args=p.parse_args()
sys.path.insert(0,str(args.scripts.resolve()))
from diagram import render,write
from evidence import patch,read,verify
from draw import check
base=Path(__file__).resolve().parents[1]/'examples'
spec=read(base/'spec.json')
observed={}
def probe(name,change,expect=True):
    s=copy.deepcopy(spec)
    change(s)
    issues=[]
    try:
        verify(s,base,issues)
        tree,m=render(s,issues)
        write(tree,path/'draft.svg',issues)
        observed[name]=dict(ok=bool(issues)==expect,issues=issues)
    except Exception as ex:observed[name]=dict(ok=False,exception=repr(ex))
def hub(s):
    s.update(nodes=[dict(id='n'+str(i),kind='protein',row=i//3,col=i%3,label='Node '+str(i),refs='a') for i in range(9)],
             edges=[dict(id='link'+str(i),type='associate',refs='a',**{'from':'n4','to':'n'+str(i)}) for i in range(9) if i!=4],
             bands=[],membranes=[],required_ids=[])
def quote(s,t):
    s['refs']['b'].update(file=str(path/'context.txt'),quote=t,loc='line 1')
    (path/'context.txt').write_text(t,encoding='utf8')
with tempfile.TemporaryDirectory() as d:
    path=Path(d)
    probe('clean',lambda s:None,False)
    probe('wrong endpoints',lambda s:s['edges'][1].update({'from':'K','to':'R'}))
    probe('wrong sign',lambda s:s['edges'][1].update(type='inhibit'))
    probe('stripped hedge',lambda s:s['edges'][4].update(uncertain=False))
    probe('association to causal',lambda s:s['edges'][5].update(type='activate'))
    probe('detached route',lambda s:s['edges'][0].update(points=[[0,20],[120,20]]))
    probe('off membrane',lambda s:s['nodes'][1].update(row=3,transmembrane=True))
    probe('untraced measurement',lambda s:(s.update(scale={'domain':[0,2],'label':'AU'}),s['nodes'][1].update(value=1.1)))
    probe('omitted branch',lambda s:(s.update(required_ids=['e6']),s['edges'].pop()))
    probe('invented quote',lambda s:s['refs']['b'].update(quote='R inhibits kinase K'))
    probe('8-port routing only',hub,False)
    probe('passive',lambda s:quote(s,'Kinase K was activated by receptor R.'),False)
    probe('converse passive',lambda s:quote(s,'Receptor R was activated by kinase K.'))
    probe('negated',lambda s:quote(s,'R did not activate kinase K.'))
    probe('Chinese',lambda s:quote(s,'R 抑制 K。'))
    c={'type':'object','properties':{'case_id':{},'note':{}},'required':['case_id']}
    errors=check(c,{'case_id':'x'})
    observed['optional field']=dict(ok=not errors,issues=errors)
    src=path/'before.svg';out=path/'after.svg'
    raw=b'<svg><text id="a">K</text><text id="b" fill="red">K</text></svg>'
    src.write_bytes(raw)
    try:
        patch(src,[dict(target='b',id='one',old='K',new='L'),dict(target='b',attr='fill',id='two',old='red',new='blue')],out)
        observed['scoped edit']=dict(ok=src.read_bytes()==raw and out.read_bytes()==raw.replace(b'red">K',b'blue">L'))
    except Exception as ex:observed['scoped edit']=dict(ok=False,exception=str(ex))
print(json.dumps(observed,ensure_ascii=False,indent=2))
print('passed',sum(x['ok'] for x in observed.values()),'of',len(observed))
sys.exit(int(not all(x['ok'] for x in observed.values())))
