"""Byte-addressed SVG editing by ID. XML parser provides offsets, never reserializes the source."""
from xml.parsers import expat
from xml.sax.saxutils import escape
from pathlib import Path
import re, hashlib
from evidence import sha

def spans(raw):
    raw.decode('utf-8-sig')
    parser=expat.ParserCreate()
    stack=[];objects={}
    def stop(*args):raise ValueError('use static SVG without DTD')
    parser.StartDoctypeDeclHandler=stop
    def start(name,attrs):
        a=parser.CurrentByteIndex
        m=re.match(br"""<(?:[^>"']|"[^"]*"|'[^']*')*>""",raw[a:])
        if not m:raise ValueError('invalid start tag')
        b=a+m.end()
        stack.append((a,b,attrs.get('id'),name))
    def close(name):
        a,b,k,tag=stack.pop()
        if not k:return
        if k in objects:raise ValueError('duplicate source ID '+k)
        if raw[a:b].rstrip().endswith(b'/>'):c=d=b
        else:
            c=parser.CurrentByteIndex
            d=raw.index(b'>',c)+1
        objects[k]=(a,b,c,d,tag)
    parser.StartElementHandler=start;parser.EndElementHandler=close
    parser.Parse(raw,True)
    return objects

def change_range(raw,index,c):
    # Exact original fragment OR anchored field. Multiple fields may target one object.
    if 'target' not in c:
        old=c['old'].encode()
        if not old or raw.count(old)!=1:raise ValueError('require exactly one match, add context or target: '+c['id'])
        a=raw.index(old)
        return a,a+len(old),c['new'].encode()
    name=c['target']
    if name not in index:raise ValueError('unknown SVG id '+name)
    a,b,x,y,tag=index[name]
    if 'attr' in c:
        key=c['attr']
        if key=='id' or key.lower().startswith('on'):raise ValueError('immutable or active attribute')
        token=rb"""\s+"""+re.escape(key.encode())+rb"""\s*=\s*(["'])(.*?)\1"""
        m=re.search(token,raw[a:b],re.S)
        if not m:raise ValueError('missing existing attribute '+key+' on '+name)
        a,b=a+m.start(2),a+m.end(2)
        repl=escape(str(c['new']),{'"':'&quot;',"'":'&apos;'}).encode()
    else:
        if tag.split(':')[-1] not in ('text','tspan','title','desc') or b'<' in raw[b:x]:
            raise ValueError('target a plain text/tspan leaf, or use exact old/new XML')
        a,b=b,x
        repl=escape(str(c['new'])).encode()
    if 'old' in c and raw[a:b]!=str(c['old']).encode():raise ValueError('stale old value '+name)
    c['old']=raw[a:b].decode()
    return a,b,repl

def patch(src,changes,output):
    raw=Path(src).read_bytes()
    before=spans(raw)
    ranges=[]
    for c in changes:
        a,b,v=change_range(raw,before,c)
        if v==raw[a:b]:raise ValueError('no change '+c['id'])
        ranges.append((a,b,v,c))
    offset=0;buf=bytearray();retained=0;chunks=[]
    for a,b,v,c in sorted(ranges,key=lambda x:x[0]):
        if a<offset:raise ValueError('overlapping changes')
        chunks.append((offset,a,len(buf)))
        buf+=raw[offset:a]
        retained+=a-offset
        c['byte_range']=[a,b]
        c['new_byte_range']=[len(buf),len(buf)+len(v)]
        buf+=v
        offset=b
    chunks.append((offset,len(raw),len(buf)))
    retained+=len(raw)-offset
    buf+=raw[offset:]
    final=bytes(buf)
    after=spans(final)
    if not all(raw[a:b]==final[k:k+b-a] for a,b,k in chunks):raise ValueError('unrequested bytes changed')
    if not set(before)<=set(after):
        raise ValueError('lost original IDs '+str(sorted(set(before)-set(after))))
    changed=[]
    for k,(a,_,_,b,tag) in before.items():
        x,_,_,y,_=after[k]
        if raw[a:b]!=final[x:y]:changed.append(k)
    Path(output).write_bytes(final)
    return dict(original_sha256=sha(src),edited_sha256=sha(output),retained_bytes=retained,
                outside_spans_identical=True,original_ids=len(before),changed_ids_including_parents=changed,
                added_ids=sorted(set(after)-set(before)),patches=changes)
