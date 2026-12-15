"""Measure visible changes inside and outside predeclared normalized regions."""
from PIL import Image,ImageChops,ImageDraw
from math import floor,ceil,isfinite

def compare(a,b,regions,destination,issues):
    if a.size!=b.size:raise ValueError('unaligned canvases')
    w,h=a.size
    def flat(im):
        rgba=im.convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA',im.size,'white'),rgba).convert('RGB')
    delta=ImageChops.difference(flat(a),flat(b))
    r,g,blue=delta.split()
    mask=ImageChops.lighter(ImageChops.lighter(r,g),blue).point(lambda p:255 if p else 0)
    allowed=Image.new('L',mask.size)
    rows=[]
    for reg in regions:
        x,y,X,Y=reg['box']
        if not all(isfinite(z) for z in [x,y,X,Y]) or not (0<=x<X<=1 and 0<=y<Y<=1):raise ValueError('invalid normalized edit region')
        rect=(floor(x*w),floor(y*h),ceil(X*w),ceil(Y*h))
        allowed.paste(255,rect)
        count=mask.crop(rect).histogram()[255]
        rows.append(dict(id=reg['id'],pixels=count,rect=rect))
        if not count:issues.append('no change in expected region '+str(reg['id']))
    outside=ImageChops.subtract(mask,allowed) if regions else None
    unexpected=outside.histogram()[255] if regions else None
    if unexpected:issues.append(f'{unexpected} changed pixels outside declared edit regions')
    overlay=Image.new('RGB',mask.size,'white')
    overlay.paste('#006a72',mask=mask)
    if regions:overlay.paste('#ab2451',mask=outside)
    overlay.save(destination)
    return dict(canvas=a.size,changed_pixels=mask.histogram()[255],regions=rows,
        outside_pixels=unexpected,outside_box=outside.getbbox() if regions else None,change_bbox=mask.getbbox())
