from PIL import Image
from pathlib import Path
from tempfile import TemporaryDirectory
from locality import compare
with TemporaryDirectory() as d:
    dest=Path(d)/'mask.png'
    a=Image.new('RGBA',(12,10),'white')
    b=a.copy()
    regions=[dict(id='a',box=[0,0,.5,.5])]
    b.putpixel((5,4),(0,0,0,255))
    issues=[]
    assert compare(a,b,regions,dest,issues)['outside_pixels']==0 and not issues
    b.putpixel((6,4),(255,0,0,255))
    r=compare(a,b,regions,dest,issues)
    assert r['outside_pixels']==1 and r['outside_box']==(6,4,7,5) and issues
    assert compare(a,a,[],dest,[])['outside_pixels'] is None
    regions[0]['box']=[0,0,2,1]
    try:compare(a,b,regions,dest,[])
    except ValueError:pass
    else:raise AssertionError
    print('inside, boundary, collateral, unspecified and invalid region probes OK')
