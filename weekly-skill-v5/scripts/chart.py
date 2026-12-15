"""Direct CSV/TSV observations, no implicit aggregation."""
from diagram import *
from evidence import sha
import csv

def chart(s,root,issues):
    c=s['chart']; path=root/c['file']; kind=c['kind']
    if kind not in ('bar','line','scatter'):raise ValueError('choose bar, line, scatter or build custom SVG')
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f,delimiter=c.get('delimiter','\t' if path.suffix=='.tsv' else ',')))
    xs=[r[c['x']] for r in rows]; ys=c['y']
    if isinstance(ys,str):ys=[ys]
    vals=[[float(r[k]) if r[k].strip() not in ('','NA','N/A') else None for r in rows] for k in ys]
    unc=c.get('errors',{})
    if set(unc)-set(ys):raise ValueError('error columns must be keyed by plotted series')
    if unc and not c.get('error_label'):raise ValueError('name the source uncertainty measure')
    intervals={}
    for k,series in zip(ys,vals):
        if k not in unc:continue
        cols=unc[k]
        for i,v in enumerate(series):
            if v is None:continue
            if isinstance(cols,str):
                d=float(rows[i][cols])
                low,high=v-d,v+d
            else:
                low,high=(float(rows[i][col]) for col in cols)
            if not low<=v<=high:raise ValueError('bounds do not bracket observation '+k+' record '+str(i+1))
            intervals[k,i]=(low,high)
    numbers=[v for series in vals for v in series if v is not None]
    numbers.extend(t for pair in intervals.values() for t in pair)
    if not numbers or not all(map(math.isfinite,numbers)):raise ValueError('check finite data')
    lo,hi=min(numbers),max(numbers)
    if kind=='bar':lo,hi=min(0,lo),max(0,hi)
    step0=(hi-lo or 1)/5
    unit=10**math.floor(math.log10(step0))
    tick=next(z*unit for z in (1,2,2.5,5,10) if z*unit>=step0)
    if lo==hi:lo,hi=lo-tick,hi+tick
    lo,hi=math.floor(lo/tick)*tick,math.ceil(hi/tick)*tick
    if kind=='bar':
        if min(numbers)>=0:lo=0
        elif max(numbers)<=0:hi=0
        if hi==0 and any(None in col or 0 in col for col in vals):hi=tick
    colors=['#156896','#cb582b','#167568','#7a53a0','#ac3975','#81611a']
    if len(ys)>len(colors):raise ValueError('split series across panels')
    w=max(940,len(ys)*210+150,150+len(rows)*max(86,len(ys)*30) if kind=='bar' else 0)
    svg=canvas(w,645,s)
    x0,x1,y0,y1=119,w-46,140,530
    step=(x1-x0)/len(xs)
    def Y(v):return y1-(v-lo)/(hi-lo)*(y1-y0)
    if kind=='bar':
        xx=[x0+step*(i+.5) for i in range(len(xs))]
        if len(set(xs))!=len(xs):issues.append('duplicate categories, confirm grouping')
    else:
        nums=list(map(float,xs))
        if not all(map(math.isfinite,nums)):raise ValueError('check x')
        if kind=='line' and nums!=sorted(nums):issues.append('confirm nonmonotone line order')
        xx=[x0+(x-min(nums))/(max(nums)-min(nums) or 1)*(x1-x0) for x in nums]
    axes=group(svg,'axes')
    text(axes,36,105,c['ylabel']+('  ·  '+c['error_label'] if unc else ''),16,'start',bold=700,limit=w-80)
    for j in range(round((hi-lo)/tick)+1):
        v=lo+tick*j
        if abs(v)<1e-8*tick:v=0
        line(axes,(x0,Y(v)),(x1,Y(v)),'#dce4ea',1)
        text(axes,x0-13,Y(v),f'{v:.5g}',14,'end',limit=94)
    if lo<=0<=hi:line(axes,(x0,Y(0)),(x1,Y(0)),INK,1.5)
    if kind=='bar':
        for x,t in zip(xx,xs): text(axes,x,y1+23,t,15,limit=step-10)
    else:
        ticks=sorted(set(zip(xx,nums)))
        if any(b[0]-a[0]<78 for a,b in pairwise(ticks)):
            ticks=[(x0+j*(x1-x0)/5,min(nums)+j*(max(nums)-min(nums))/5) for j in range(6)]
        for x,tick_value in ticks:
            text(axes,x,y1+23,f'{tick_value:.6g}',14,limit=72)
    text(axes,w/2,586,c['xlabel'],16,bold=700)
    legend=group(svg,'legend')
    mapping=[]
    for j,k in enumerate(ys):
        g=group(svg,'series-'+str(j));col=colors[j];last=None
        box(legend,120+j*210,610,18,14,col)
        text(legend,146+j*210,617,k,15,'start',limit=174)
        for i,(x,v) in enumerate(zip(xx,vals[j])):
            ident=f'obs-{j}-{i}'
            row=dict(id=ident,record=i+1,x=xs[i],column=k,raw=rows[i][k],value=v,color=col)
            mapping.append(row)
            if kind=='bar':
                bw=.78*step/len(ys)
                x+=bw*(j-(len(ys)-1)/2)
            if v is None:
                if kind=='bar':text(g,x,Y(0)-12,'NA',13,color=MUTED,limit=bw-2)
                row.update(id=None,reason='missing, leave gap'); last=None; continue
            y=Y(v);item=group(g,ident)
            if kind=='bar':
                if v==0:text(item,x,Y(0)-12,'0',13,color=col)
                box(item,x-bw*.46,min(y,Y(0)),bw*.92,abs(y-Y(0)),col)
            else:
                if kind=='line' and last:line(item,last,(x,y),col,2.5)
                el(item,'circle',cx=x,cy=y,r=4.5,fill=col)
                last=(x,y)
            item.set('data-record',str(i+1))
            item.set('data-column',k)
            item.set('data-value',rows[i][k])
            if (k,i) in intervals:
                low,high=intervals[k,i]
                row.update(interval=[low,high],interval_columns=unc[k],definition=c['error_label'])
                for color,sw in [('white',4),(INK,1.8)]:
                    line(item,(x,Y(low)),(x,Y(high)),color,sw)
                    for bound in [low,high]:line(item,(x-7,Y(bound)),(x+7,Y(bound)),color,sw)
                if kind!='bar':el(item,'circle',cx=x,cy=y,r=4.5,fill=col)
            row['xy']=[x,y]
    return svg,dict(x_column=c['x'],xlabel=c['xlabel'],ylabel=c['ylabel'],file=c['file'],sha256=sha(path),y_domain=[lo,hi],observations=mapping)
