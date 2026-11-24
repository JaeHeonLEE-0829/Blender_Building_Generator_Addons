"""Scoped maintenance: transparent NTFS compression, verified cache deletion.

Plans are immutable per-file records. No recursive delete, link traversal,
cache adoption, process termination, or changes to user originals/settings.
"""
from pathlib import Path
import argparse,ctypes,gzip,hashlib,json,os,shutil,stat,time
from ctypes import wintypes as w


def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while block:=f.read(1024*1024):h.update(block)
    return h.hexdigest()


def inside(path,root):
    # A full Windows canonical-path query resolves *all* ancestors. Requiring
    # equality to the supplied absolute path rejects even an in-root junction,
    # without separately restatting the same ancestors for every cache file.
    original=os.path.abspath(os.fspath(path));actual=os.path.realpath(original,strict=True)
    owned=os.path.realpath(os.fspath(root),strict=True)
    if os.path.normcase(original)!=os.path.normcase(actual):raise ValueError('Redirected/reparse path preserved: '+original)
    if os.path.normcase(os.path.commonpath((actual,owned)))!=os.path.normcase(owned):raise ValueError('Path outside owned root: '+original)
    path=Path(original);info=path.lstat()
    if getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:raise ValueError('Reparse file preserved: '+original)
    return path


def plan(inventory,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    rows=[]
    with gzip.open(Path(inventory)/'inventory-files.jsonl.gz','rt',encoding='utf8') as f:
        for line in f:rows.append(json.loads(line))
    names={p.casefold() for p,_,_,_ in rows};created=time.time();actions=[]
    uv=Path(r'C:\Users\pllop\AppData\Local\uv\cache');dev=Path(r'D:\BuildingCreatorDevelopment')
    protected=uv/'archive-v0/NwnhvScPh6ojRkaR'
    for text,size,mtime,attrs in rows:
        p=Path(text);action=None;reason=None;root=None
        if p.is_relative_to(dev) and p.suffix=='.pyc' and '__pycache__' in p.parts:
            source=p.parent.parent/(p.name.split('.cpython-')[0]+'.py')
            if str(source).casefold() in names:
                action='delete-derived-bytecode';reason='Development-only CPython cache with preserved adjacent exact source; no Blender/test process. No source/resource deletion.';root=dev
        elif p.is_relative_to(dev/'full-goal-20261025') or p.is_relative_to(dev/'repository-data'):
            if p.suffix=='.json' and size>=65536:
                action='compress-in-place';reason='Owned historical development JSON; preserve exact bytes, original paths, references and evidence. Transparent NTFS compression only.';root=dev
        elif p.is_relative_to(uv/'archive-v0') and not p.is_relative_to(protected):
            if size>=32768 and p.suffix.lower() in ('.py','.pyc','.pyd','.dll','.chm','.dic','.exe','.bin','.lib','.json') and mtime<created*1e9-86400*1e9:
                action='compress-in-place';reason='Cold uv-derived package payload, not active MCP environment; preserve cache paths/bytes and metadata. Skip hardlinks, writers and live paths.';root=uv/'archive-v0'
        if action:actions.append({'path':str(p),'root':str(root),'action':action,'bytes':size,'mtime_ns':mtime,'reason':reason})
    # Independent, bounded categories can be applied separately.
    for category,predicate in [('C-compress',lambda r:r['path'].startswith('C:')),('D-compress',lambda r:r['action']=='compress-in-place' and r['path'].startswith('D:')),('D-bytecode',lambda r:r['action']=='delete-derived-bytecode')]:
        selected=[r for r in actions if predicate(r)]
        with gzip.open(out/(category+'-plan.jsonl.gz'),'xt',encoding='utf8',compresslevel=3) as f:
            for row in selected:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    report={'created':created,'free_before':{p:shutil.disk_usage(p)._asdict() for p in ('C:\\','D:\\')},'excluded':['Source/Git/install/user scenes/presets/assets/recovery/Codex history and settings/other projects/active MCP archive NwnhvScPh6ojRkaR/cache metadata/all reparse points','uv prune refused active lock; no force or direct cache deletion','Final .blend/.blend1/render/EXR/ZIP samples retained at existing paths','Unknown temporary portable resources retained; no blanket private-temp deletion'],
            'categories':{k:{'files':sum(1 for r in actions if predicate(r)),'logical_bytes':sum(r['bytes'] for r in actions if predicate(r))} for k,predicate in [('C-compress',lambda r:r['path'].startswith('C:')),('D-compress',lambda r:r['action']=='compress-in-place' and r['path'].startswith('D:')),('D-bytecode',lambda r:r['action']=='delete-derived-bytecode')]}}
    (out/'plan-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False),flush=True)


def winapi():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.c_void_p,w.DWORD,w.DWORD,w.HANDLE];k.CreateFileW.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    k.DeviceIoControl.argtypes=[w.HANDLE,w.DWORD,ctypes.c_void_p,w.DWORD,ctypes.c_void_p,w.DWORD,ctypes.POINTER(w.DWORD),ctypes.c_void_p];k.DeviceIoControl.restype=w.BOOL
    k.GetCompressedFileSizeW.argtypes=[w.LPCWSTR,ctypes.POINTER(w.DWORD)];k.GetCompressedFileSizeW.restype=w.DWORD
    return k


def allocated(k,path):
    hi=w.DWORD();ctypes.set_last_error(0);lo=k.GetCompressedFileSizeW(str(path),ctypes.byref(hi))
    if lo==0xffffffff and ctypes.get_last_error():raise ctypes.WinError(ctypes.get_last_error())
    return (hi.value<<32)|lo


def apply(planfile,receipt):
    receipt=Path(receipt)
    if receipt.exists():raise FileExistsError(receipt)
    k=winapi();summary={'plan':str(planfile),'started':time.time(),'applied':0,'skipped':0,'logical_deleted':0,'allocated_saved':0,'failures':0,'drives_before':{p:shutil.disk_usage(p)._asdict() for p in ('C:\\','D:\\')}}
    # Receipt is append-only; a crash never loses completed-file evidence.
    with gzip.open(planfile,'rt',encoding='utf8') as src,receipt.open('x',encoding='utf8') as log:
        for index,line in enumerate(src):
            row=json.loads(line);p=Path(row['path']);handle=None;result={'path':str(p),'action':row['action']}
            try:
                inside(p,row['root']);info=p.stat()
                if info.st_size!=row['bytes'] or info.st_mtime_ns!=row['mtime_ns']:raise ValueError('Changed since inventory; preserved')
                if info.st_nlink>1:raise ValueError('Hardlink protected; preserved')
                # No concurrent writer/deletion allowed; no global cache lock bypass.
                handle=k.CreateFileW(str(p),0x80000000|0x40000000,1,None,3,0,None)
                if handle==ctypes.c_void_p(-1).value:handle=None;raise ctypes.WinError(ctypes.get_last_error())
                digest=sha(p);before=allocated(k,p)
                if row['action']=='compress-in-place':
                    fmt=w.WORD(2);returned=w.DWORD()
                    if not k.DeviceIoControl(handle,0x9c040,ctypes.byref(fmt),2,None,0,ctypes.byref(returned),None):raise ctypes.WinError(ctypes.get_last_error())
                    after=allocated(k,p)
                    if sha(p)!=digest or p.stat().st_size!=row['bytes']:raise RuntimeError('COMPRESSION BYTE VERIFICATION FAILED')
                    result.update(passed=True,sha256=digest,before_allocated=before,after_allocated=after,exact_readback=True,original_path_retained=True)
                    summary['allocated_saved']+=before-after
                elif row['action']=='delete-derived-bytecode':
                    source=p.parent.parent/(p.name.split('.cpython-')[0]+'.py')
                    inside(source,row['root']);source_hash=sha(source)
                    # Release only our own exclusive handle before the exact-file unlink.
                    k.CloseHandle(handle);handle=None
                    if sha(p)!=digest:raise ValueError('Bytecode changed before deletion; preserved')
                    p.unlink()
                    if not source.exists() or sha(source)!=source_hash:raise RuntimeError('SOURCE PRESERVATION FAILED')
                    result.update(passed=True,sha256=digest,source=str(source),source_sha256=source_hash,source_preserved=True)
                    summary['logical_deleted']+=row['bytes'];summary['allocated_saved']+=before
                else:raise ValueError('Unsupported action')
                summary['applied']+=1
            except (OSError,ValueError) as exc:
                result.update(skipped=True,reason=str(exc));summary['skipped']+=1
            except BaseException as exc:
                result.update(failed=True,reason=str(exc));summary['failures']+=1;log.write(json.dumps(result,ensure_ascii=False)+'\n');log.flush();raise
            finally:
                if handle:k.CloseHandle(handle)
            log.write(json.dumps(result,ensure_ascii=False)+'\n')
            if index%100==0:log.flush()
            if index%1000==0:print(json.dumps({k:summary[k] for k in ('applied','skipped','allocated_saved')}) ,flush=True)
    summary.update(finished=time.time(),drives_after={p:shutil.disk_usage(p)._asdict() for p in ('C:\\','D:\\')})
    receipt.with_suffix('.summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='operation',required=True)
    a=sub.add_parser('plan');a.add_argument('inventory');a.add_argument('destination')
    a=sub.add_parser('apply');a.add_argument('planfile');a.add_argument('receipt')
    a=p.parse_args()
    if a.operation=='plan':plan(a.inventory,a.destination)
    else:apply(a.planfile,a.receipt)
