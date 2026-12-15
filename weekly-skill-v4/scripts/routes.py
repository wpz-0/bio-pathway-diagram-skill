"""Deterministic orthogonal routes. Sample independent ports and outer lanes."""
import math
from itertools import pairwise
from collections import defaultdict

def positions(s):
    nodes=s['nodes'];bands=s.get('bands',[])
    # If layers are unspecified in an unbanded diagram, align siblings by upstream depth.
    if not bands and not any('row' in n or 'col' in n for n in nodes):
        pred=defaultdict(list)
        for e in s.get('edges',[]):
            if not e.get('feedback') and e['type'] not in ('unknown','bind','associate','reversible'):
                pred[e['to']].append(e['from'])
        order={}
        pending=[n['id'] for n in nodes]
        while pending:
            free=[k for k in pending if all(j in order for j in pred[k])]
            if not free:free=[pending[0]]
            for k in free:
                order[k]=max([order[j]+1 for j in pred[k] if j in order] or [0])
                pending.remove(k)
        if max(order.values(),default=0):
            counts=defaultdict(int)
            for n in nodes:
                c=order[n['id']]
                n.update(col=c,row=counts[c])
                counts[c]+=1
    used=defaultdict(set)
    for n in nodes:
        if 'row' not in n:n['row']=bands.index(n['band']) if bands else 0
        if 'col' in n:used[n['row']].add(n['col'])
    for n in nodes:
        row=used[n['row']]
        if 'col' not in n:
            n['col']=next(i for i in range(len(row)+1) if i not in row)
            row.add(n['col'])

def near_port(pt,xy):
    x,y=[abs(a-b) for a,b in zip(pt,xy)]
    return (90<=x<=109 and y<=33) or (34<=y<=54 and x<=91)

def segment_hit(a,b,x,y,pad=8):
    return min(a[0],b[0])<x+94+pad and max(a[0],b[0])>x-94-pad and min(a[1],b[1])<y+36+pad and max(a[1],b[1])>y-36-pad

def relation(a,b,c,d):
    h=a[1]==b[1]
    if h==(c[1]==d[1]):
        i=0 if h else 1
        if abs(a[1-i]-c[1-i])>9:return 0
        return 90 if min(max(a[i],b[i]),max(c[i],d[i]))>max(min(a[i],b[i]),min(c[i],d[i])) else 0
    if not h:a,b,c,d=c,d,a,b
    return int(min(c[1],d[1])<=a[1]<=max(c[1],d[1]) and min(a[0],b[0])<=c[0]<=max(a[0],b[0]))

def port(p,i,offset):
    # move along the face of a node, retaining orthogonality at the first bend
    j=1 if i==0 else -2
    a,b=p[i],p[j]
    axis=0 if a[1]==b[1] else 1
    a[axis]+=int(math.copysign(98 if axis==0 else 40,b[axis]-a[axis]))
    a[1-axis]+=offset
    if len(p)>2:b[1-axis]+=offset

def route(u,v,xy,used,ports):
    x,y=xy[u]; z,t=xy[v]
    if u==v:return [(x+98,y),(x+142,y),(x+142,y-71),(x+50,y-71),(x+50,y-40)]
    options=[]
    if x==z or y==t:options.append([(x,y),(z,t)])
    else:options.extend([[(x,y),(z,y),(z,t)],[(x,y),(x,t),(z,t)]])
    for sign in (-1,1):
        for dy in (75,99):
            for m in sorted({y+sign*dy,t+sign*dy}):
                if x!=z:options.append([(x,y),(x,m),(z,m),(z,t)])
        for dx in (130,155):
            for m in sorted({x+sign*dx,z+sign*dx}):
                if y!=t:options.append([(x,y),(m,y),(m,t),(z,t)])
    for rail in (min(py for px,py in xy.values())-97,max(py for px,py in xy.values())+97):
        for d in (-1,1):
            for e in (-1,1):
                m,n=x+d*143,z+e*143
                if m!=n:options.append([(x,y),(m,y),(m,rail),(n,rail),(n,t),(z,t)])
    best,bestscore=None,float('inf')
    for opt in options:
        offsets=[(0,0)]
        if ports[u] or ports[v]:
            offsets.extend([(1,1),(-1,-1)])
            if len(opt)>2:offsets.extend([(0,1),(0,-1),(1,0),(-1,0),(1,-1),(-1,1)])
        for j,k in offsets:
            path=[list(pt) for pt in opt]
            port(path,0,j*(20 if opt[0][1]==opt[1][1] else 42))
            port(path,-1,k*(20 if opt[-1][1]==opt[-2][1] else 42))
            seg=list(pairwise(path))
            cost=sum(math.dist(a,b) for a,b in seg)+54*(len(seg)-1)+7*(abs(j)+abs(k))
            if cost>=bestscore:continue
            if any(math.dist(a,b)<18 for a,b in seg):continue
            cost+=30000*sum(math.dist(pt,q)<18 for name,pt in ((u,path[0]),(v,path[-1])) for q in ports[name])
            if cost>=bestscore:continue
            cost+=1000000*sum(segment_hit(a,b,*pt,4) for a,b in seg for key,pt in xy.items() if key not in (u,v))
            if any(segment_hit(a,b,x,y,2) for a,b in seg[1:]) or any(segment_hit(a,b,z,t,2) for a,b in seg[:-1]):cost+=1000000
            if cost>=bestscore:continue
            cost+=200*sum(relation(a,b,c,d) for a,b in seg for c,d in used)
            if cost<bestscore:bestscore,best=cost,path
    if best is None:raise ValueError('cannot route '+u+' to '+v)
    return best
