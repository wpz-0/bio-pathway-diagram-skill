"""One entry for inspection, rendering, revision and contract audit."""
import os,sys,traceback,shutil,argparse,json
from pathlib import Path
from evidence import read,save,verify,index,patch,sha
import diagram
from export import export
from chart import chart
from ledger import write_ledger,write_report
from time import monotonic
from claims import many

def resolve(v,s,report,files):
    # Explicit contract bindings in the case author's own types
    if isinstance(v,list):return [resolve(x,s,report,files) for x in v]
    if isinstance(v,dict):return {k:resolve(x,s,report,files) for k,x in v.items()}
    if not isinstance(v,str) or not v.startswith('$'):return v
    paths={k.rsplit('.',1)[-1]:k for k in files if k.startswith(s.get('name','figure')+'.')}
    tokens={'$'+k:x for k,x in paths.items()}
    for k in ['nodes','edges','claims','caption','history','main_result','context','scale']:
        if k in s:tokens['$'+k]=s[k]
    for k in ['refs','changes','uncertainty','missing_material','export','coverage','mapping','edit','human_confirmation']:
        if k in report:tokens['$'+k]=report[k]
    tokens['$files']=files
    return tokens.get(v,v)

def references_changed(report,root):
    errors=[]
    for key,r in report['refs'].items():
        path=root/r['file']
        if not path.is_file() or sha(path)!=r.get('sha256'):errors.append('source changed or missing '+key)
    if report.get('input_sha256') and sha(root/'case.json')!=report['input_sha256']:errors.append('different case input')
    return errors


def fields(c):
    if isinstance(c,list):
        return [v if isinstance(v,str) else v.get('name',v.get('field',v.get('key'))) for v in c if isinstance(v,(dict,str))]
    if not isinstance(c,dict):return []
    keys=[]
    for key in ('required','required_fields','fields','properties','required_keys','result_fields'):
        if isinstance(c.get(key),list): keys+=fields(c[key])
        elif isinstance(c.get(key),dict): keys+=list(c[key])
    return list(dict.fromkeys(x for x in keys if x)) or [k for k in c if k not in ('type','additionalProperties','$schema','description','title')]

def check(contract,result):
    errors=[]
    needed=fields(contract)
    if isinstance(contract,dict) and 'properties' in contract:
        needed=contract.get('required',[])
    for k in needed:
        if k not in result or result[k] is None or result[k]=='':errors.append('unfilled: '+str(k))
    if isinstance(contract,dict) and 'properties' in contract:
        try:
            import jsonschema
            Validator=jsonschema.validators.validator_for(contract)
            errors.extend(e.json_path+' '+e.message[:240] for e in Validator(contract).iter_errors(result))
        except ImportError:print('jsonschema unavailable: keys checked only')
        except Exception as e:errors.append(str(e))
    return errors

def main():
    started=monotonic()
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['inspect','build','audit'])
    p.add_argument('--input',type=Path,default=Path('/input'))
    p.add_argument('--out',type=Path,default=Path('/app/output'))
    p.add_argument('--work',type=Path,default=Path('/app/work/index'))
    p.add_argument('--spec',type=Path,default=Path('/app/work/spec.json'))
    p.add_argument('--quick',action='store_true',help='preflight without export, writes nothing to output')
    args=p.parse_args()
    root,out=args.input,args.out
    if args.action=='inspect':
        index(root,args.work)
        if (root/'case.json').exists():
            contract=read(root/'case.json').get('output_contract',{})
            save(args.work/'fields.json',{k:None for k in fields(contract)})
        return
    case=read(root/'case.json') if (root/'case.json').exists() else {}
    contract=case.get('output_contract',{})
    rp=out/'result.json'
    if args.action=='audit':
        r=read(rp); errors=check(contract,r)
        if r.get('case_id')!=case.get('case_id'):errors.append('wrong case_id')
        report=read(out/'audit.json')
        errors.extend(references_changed(report,root))
        if not report.get('export',{}).get('engine'):errors.append('no successful render')
        for fn,d in report.get('files',{}).items():
            if not (out/fn).is_file() or sha(out/fn)!=d:errors.append('file changed or missing: '+fn)
        print(json.dumps(dict(status=r.get('status'),errors=errors,build_issues=report['issues'],keys=fields(contract)),ensure_ascii=False))
        return int(bool(errors or report['issues']))
    s=read(args.spec)
    if args.quick:
        issues=[]
        verify(s,root,issues)
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            trial=Path(temp)/'trial.svg'
            if s.get('edit'):patch(root/s['edit'],s.get('changes',[]),trial)
            elif s.get('custom'):diagram.X.parse(args.spec.parent/s['custom'])
            else:
                tree,m=chart(s,root,issues) if 'chart' in s else diagram.render(s,issues)
                diagram.write(tree,trial,issues)
                print('edge crossings:',m.get('crossings',0))
        print(json.dumps(dict(contract=fields(contract),issues=issues),ensure_ascii=False))
        return int(bool(issues))
    out.mkdir(parents=True,exist_ok=True)
    name=s.get('name','figure')
    if name in ('original','original-preview') and s.get('edit'):raise ValueError('reserved revision name')
    if not name or Path(name).name!=name or name in ('.','..'):raise ValueError('name must be a plain filename stem')
    svg=out/(name+'.svg')
    if root.resolve() in svg.resolve().parents:raise ValueError('keep input immutable, separate --out')
    cid=case.get('case_id',s.get('case_id'))
    issues=[]
    if not cid:issues.append('missing case_id')
    if not s.get('changes') and not s.get('history'):s['history']=['Created '+svg.name+' from spec.json']
    if not s.get('uncertainty'):s['uncertainty']=[]
    refs=verify(s,root,issues)
    report=dict(case_id=cid,version='5.0',issues=issues,refs=refs,changes=s.get('changes',[]),
                uncertainty=s.get('uncertainty',[]),missing_material=s.get('missing_material',[]),
                human_confirmation=s.get('human_confirmation','pending'),files={})
    if (root/'case.json').exists():report['input_sha256']=sha(root/'case.json')
    report['history']=s.get('history',[])
    def record(f):
        if f.exists():report['files'][f.name]=sha(f)
    save(out/'spec.json',s)
    record(out/'spec.json')
    if not rp.exists():
        save(rp,dict(case_id=cid,status='partial',verification='audit.json',artifacts=['spec.json'],issues=['build in progress']))
    save(out/'audit.json',report)
    work=out/'.build'
    work.mkdir(exist_ok=True)
    import tempfile
    try:
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            draft=Path(tmp)/svg.name
            if s.get('edit'):
                original=root/s['edit']
                if not s.get('changes'):raise ValueError('specify exact changes')
                report['edit']=patch(original,s['changes'],draft)
                base=out/'original.svg'
                if base==svg:raise ValueError('use another name')
                shutil.copyfile(original,base);record(base)
            elif s.get('custom'):
                src=args.spec.parent/s['custom']
                shutil.copyfile(src,draft)
                if not s.get('claims'):issues.append('supply claims for custom SVG')
            else:
                tree,report['mapping']=chart(s,root,issues) if 'chart' in s else diagram.render(s,issues)
                diagram.write(tree,draft,issues)
            shutil.copyfile(draft,svg);record(svg)
            save(out/'spec.json',s);record(out/'spec.json')
            save(out/'audit.json',report)
            if s.get('nodes') and s.get('edges') and not any(s.get(k) for k in ('chart','custom','edit')):
                from topology import review
                graph=review(s,issues)
                save(out/'topology.json',graph)
                record(out/'topology.json')
            try:write_ledger(draft,s,report,out)
            except Exception as ex:issues.append('ledger failed: '+repr(ex))
            exp=report['export']=export(draft,int(s.get('dpi',300)),issues)
            if exp.get('engine'):
                if s.get('min_pt') and exp.get('minFontPx') and exp['minFontPx']*.75<float(s['min_pt']):
                    issues.append('text below requested min_pt at target width')
                for ext in ['.pdf','.png']:
                    f=svg.with_suffix(ext)
                    shutil.copyfile(draft.with_suffix(ext),f);record(f)
                if s.get('edit') and s.get('compare',True):
                    before=Path(tmp)/'before-check.svg'
                    if before==draft: before=Path(tmp)/'other-check.svg'
                    shutil.copyfile(original,before)
                    warnings=[]
                    pre=export(before,int(s.get('dpi',300)),warnings)
                    report['edit']['before_checks']=dict(engine=pre.get('engine'),warnings=warnings)
                    if pre.get('engine'):
                        prev=out/'original-preview.png'
                        shutil.copyfile(before.with_suffix('.png'),prev);record(prev)
                        try:
                            from PIL import Image,ImageChops
                            with Image.open(prev) as a, Image.open(svg.with_suffix('.png')) as b:
                                if a.size==b.size:
                                    from locality import compare
                                    mask=out/'revision-mask.png'
                                    locality=compare(a,b,s.get('edit_regions',[]),mask,issues)
                                    record(mask)
                                    report['edit']['locality']=locality
                                    bounds=locality['change_bbox']
                                    report['edit']['pixel_change_bbox']=bounds
                                    if not bounds:issues.append('no visible pixel change, verify edit')
                                else:
                                    report['edit']['resized']=[a.size,b.size]
                                    if s.get('edit_regions'):issues.append('Cannot check edit regions after canvas resize')
                        except ImportError:report['edit']['comparison']='inspect both images manually'
    except Exception as ex:
        issues.append('build failed: '+repr(ex))
        traceback.print_exc()
    try:work.rmdir()
    except OSError:pass
    report['elapsed_s_to_artifacts']=round(monotonic()-started,3)
    try:write_report(out,s,report)
    except Exception as ex:issues.append('notes failed: '+repr(ex))
    if s.get('edit_regions') and not report.get('edit',{}).get('locality'):
        issues.append('Requested locality check unavailable')
    files=list(report['files'])+['audit.json']
    r=dict(case_id=cid,status=s.get('status','partial'),artifacts=files,sources=refs,
           uncertainty=report['uncertainty'],missing_material=report['missing_material'],
           change_log=report['changes'] or s.get('history',[]),issues=issues,verification='audit.json')
    if s.get('main_result'):r['main_result']=s['main_result']
    if s.get('caption'):r['caption']=s['caption']
    if report.get('coverage'):r['coverage']=report['coverage']
    if report.get('export',{}).get('engine'):
        r.update(editable=svg.name,previews=[svg.with_suffix('.png').name,svg.with_suffix('.pdf').name])
    r.update(resolve(s.get('result',{}),s,report,files))
    r['case_id']=cid
    if isinstance(contract,dict) and contract.get('additionalProperties') is False:
        allowed=set(fields(contract))|{'case_id'}
        r={k:v for k,v in r.items() if k in allowed}
    if issues or report['missing_material']:
        if 'status' in r:r['status']='partial'
    missing=check(contract,r)
    # A draft may use a provisional status outside the final contract enum.
    # Keep this warning separate so finish can validate the reviewed value.
    if r.get('status')=='partial':
        report['draft_only']=[m for m in missing if m.startswith('$.status ')]
        missing=[m for m in missing if not m.startswith('$.status ')]
    def missing_refs(v):
        if isinstance(v,dict):
            for item in v.values():missing_refs(item)
        elif isinstance(v,list):
            for item in v:missing_refs(item)
        elif isinstance(v,str) and v in ('$svg','$png','$pdf','$main_result','$caption','$nodes','$edges','$refs','$export','$changes','$coverage','$mapping','$edit','$scale'):
            missing.append('unresolved binding '+v)
    missing_refs(r)
    for fn in many(s.get('required_files')):
        if fn not in files and fn!='result.json' and not (out/fn).is_file():missing.append('requested file missing '+str(fn))
    if missing:
        if 'status' in r:r['status']='partial'
        issues.extend(missing)
    report.update(contract_fields=fields(contract),status=r.get('status'))
    save(out/'audit.json',report)
    save(rp,r)
    print(json.dumps(dict(result=str(rp),status=r.get('status'),files=files,issues=issues,engine=report.get('export',{}).get('engine')),ensure_ascii=False))
    return int(bool(issues))

if __name__=='__main__':sys.exit(main())
