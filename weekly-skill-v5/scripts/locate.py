"""Find local evidence windows and render physical PDF pages or crops."""
from pathlib import Path
import argparse,shutil,subprocess,json,re
from evidence import pages,sha

def windows(files,terms,limit):
    hits=[]
    for f in files:
        try:pp=pages(f)
        except Exception as ex:
            print('cannot read',f,str(ex));continue
        for i,page in enumerate(pp,1):
            lines=page.splitlines()
            for j,line in enumerate(lines):
                found=[t for t in terms if t.casefold() in line.casefold()]
                if not found:continue
                context=' '.join(lines[max(0,j-2):j+3])
                score=len(found)*3+sum(t.casefold() in context.casefold() for t in terms)
                hits.append((score,dict(file=str(f),page=i,line_index=j+1,match=found,context=context[:850])))
    return [hit for score,hit in sorted(hits,key=lambda x:-x[0])[:limit]]

def panel(f,n,crop,dpi,out):
    out.parent.mkdir(exist_ok=True,parents=True)
    if n<1 or not 60<=dpi<=600:raise ValueError('use a 1-based page and 60–600 dpi')
    if crop and not (0<=crop[0]<crop[2]<=1 and 0<=crop[1]<crop[3]<=1):raise ValueError('crop boundaries are fractions')
    try:
        import fitz
        with fitz.open(f) as doc:
            p=doc[n-1]
            if p.rotation:raise ImportError('rotated page')
            w,h=p.rect.width,p.rect.height
            clip=fitz.Rect(*[x*y for x,y in zip(crop,[w,h,w,h])]) if crop else None
            p.get_pixmap(dpi=dpi,clip=clip).save(str(out))
    except ImportError:
        if not shutil.which('pdftoppm'):raise RuntimeError('use an installed PDF renderer to inspect the page')
        subprocess.run(['pdftoppm','-f',str(n),'-l',str(n),'-singlefile','-r',str(dpi),'-png',str(f),str(out.with_suffix(''))],check=True)
        if crop:
            from PIL import Image
            with Image.open(out) as im:
                patch=im.crop(tuple(round(x*y) for x,y in zip(crop,im.size*2)))
            patch.save(out)
    print(json.dumps(dict(source=str(f),sha256=sha(f),page=n,crop=crop,dpi=dpi,preview=str(out)),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--find',nargs='+')
    p.add_argument('--limit',type=int,default=12)
    p.add_argument('--page',type=int)
    p.add_argument('--crop',type=float,nargs=4)
    p.add_argument('--dpi',type=int,default=160)
    p.add_argument('--out',type=Path,default=Path('/app/work/panel.png'))
    a=p.parse_args()
    if a.find:
        paths=sorted(f for f in a.path.rglob('*') if f.is_file() and f.suffix.lower() in ('.pdf','.md','.txt','.docx','.csv','.tsv')) if a.path.is_dir() else [a.path]
        for h in windows(paths,a.find,a.limit):print(json.dumps(h,ensure_ascii=False))
    if a.page is not None:panel(a.path,a.page,a.crop,a.dpi,a.out)
    if not a.find and a.page is None:p.error('supply --find or --page')
