"""Finalize reviewed outputs without rerendering. Check the result and byte identity first."""
import argparse,json,sys,os
from pathlib import Path
from evidence import read,save,sha
from draw import check,references_changed

def finish(root,out,status,note):
    report=read(out/'audit.json')
    case=read(root/'case.json')
    result=read(out/'result.json')
    errors=report.get('issues',[])[:]+references_changed(report,root)
    if report['case_id']!=case['case_id'] or result['case_id']!=case['case_id']:errors.append('case_id mismatch')
    if report.get('missing_material'):errors.append('unresolved missing material')
    for path,digest in report['files'].items():
        if not (out/path).is_file() or sha(out/path)!=digest:errors.append('modified '+path)
    if not report.get('export',{}).get('engine'):errors.append('export unavailable')
    if 'status' in result:result['status']=status
    errors+=check(case.get('output_contract',{}),result)
    if errors:return dict(ok=False,issues=errors)
    report['status']=status
    report['agent_review']=note
    for file,obj in [('result.json',result),('audit.json',report)]:
        tmp=out/(file+'.new')
        save(tmp,obj);os.replace(tmp,out/file)
    return dict(ok=True,status=status,review=note)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,default=Path('/input'))
    p.add_argument('--out',type=Path,default=Path('/app/output'))
    p.add_argument('--status',required=True)
    p.add_argument('--review',required=True)
    a=p.parse_args()
    r=finish(a.input,a.out,a.status,a.review)
    print(json.dumps(r,ensure_ascii=False))
    sys.exit(int(not r['ok']))
