"""Second, bounded C: pass: compress only a fully enumerated cold hardlink set.

No uv entry is removed. Every link must stay inside the cache and outside
every live cache environment; inode, names and full bytes are rechecked.
"""
from pathlib import Path
import ctypes,gzip,json,os,shutil,time
from ctypes import wintypes as w
from development_storage import inside,sha,winapi,allocated
from development_inventory import files


def link_names(path):
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.FindFirstFileNameW.argtypes=[w.LPCWSTR,w.DWORD,ctypes.POINTER(w.DWORD),w.LPWSTR];k.FindFirstFileNameW.restype=w.HANDLE
    k.FindNextFileNameW.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD),w.LPWSTR];k.FindNextFileNameW.restype=w.BOOL
    k.FindClose.argtypes=[w.HANDLE];k.FindClose.restype=w.BOOL
    n=w.DWORD(32768);buf=ctypes.create_unicode_buffer(n.value);handle=k.FindFirstFileNameW(str(path),0,ctypes.byref(n),buf)
    if handle==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    result=[str(path.drive)+buf.value]
    try:
        while True:
            n.value=32768
            if not k.FindNextFileNameW(handle,ctypes.byref(n),buf):
                if ctypes.get_last_error()!=38:raise ctypes.WinError(ctypes.get_last_error())
                break
            result.append(str(path.drive)+buf.value)
    finally:k.FindClose(handle)
    return sorted(result,key=str.casefold)


def prepare(root,previous_receipt,out,active_roots):
    root=Path(root).resolve();out=Path(out);protected=set();seen=set();rows=[];skips=[]
    for active in map(Path,active_roots):
        if not active.resolve().is_relative_to(root):raise ValueError('Active root outside specified cache')
        for p,_ in files(active):
            s=Path(p).stat();protected.add((s.st_dev,s.st_ino))
    with Path(previous_receipt).open(encoding='utf8') as f:
        for line in f:
            r=json.loads(line)
            if not r.get('skipped') or 'Hardlink protected' not in r.get('reason',''):continue
            p=inside(r['path'],root);s=p.stat();identity=(s.st_dev,s.st_ino)
            if identity in seen:continue
            seen.add(identity)
            try:
                if identity in protected:raise ValueError('File is shared with a live MCP environment')
                links=link_names(p)
                if len(links)!=s.st_nlink:raise ValueError('Unstable hardlink set')
                for text in links:
                    q=inside(text,root)
                    if any(q.is_relative_to(Path(a)) for a in active_roots):raise ValueError('Active MCP hardlink')
                    qs=q.stat()
                    if (qs.st_dev,qs.st_ino)!=identity:raise ValueError('Hardlink identity changed')
                rows.append({'path':str(p),'root':str(root),'links':links,'identity':identity,'bytes':s.st_size,'mtime_ns':s.st_mtime_ns,'reason':'All hardlinks enumerated inside inactive uv cache; no active environment inode or outside dependency. Transparent compression; no entry/path removal.'})
            except (OSError,ValueError) as exc:skips.append({'path':str(p),'reason':str(exc)})
    out.mkdir(exist_ok=False)
    with gzip.open(out/'plan.jsonl.gz','xt',encoding='utf8',compresslevel=3) as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    summary={'files':len(rows),'unique_logical_bytes':sum(r['bytes'] for r in rows),'protected_inodes':len(protected),'active_roots':active_roots,'skipped':skips,'no_cache_entries_deleted':True,'free_before':shutil.disk_usage('C:\\')._asdict()}
    (out/'plan-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps({k:v for k,v in summary.items() if k!='skipped'}),flush=True)


def apply(out):
    out=Path(out);k=winapi();summary={'applied':0,'skipped':0,'allocated_saved':0,'started':time.time(),'free_before':shutil.disk_usage('C:\\')._asdict()}
    with gzip.open(out/'plan.jsonl.gz','rt',encoding='utf8') as src,(out/'receipt.jsonl').open('x',encoding='utf8') as log:
        for i,line in enumerate(src):
            r=json.loads(line);p=inside(r['path'],r['root']);handle=None;result={'path':str(p)}
            try:
                s=p.stat()
                if [s.st_dev,s.st_ino]!=r['identity'] or s.st_size!=r['bytes'] or s.st_mtime_ns!=r['mtime_ns']:raise ValueError('File changed; preserved')
                if link_names(p)!=r['links']:raise ValueError('Hardlink graph changed; preserved')
                for q in r['links']:inside(q,r['root'])
                handle=k.CreateFileW(str(p),0x80000000|0x40000000,1,None,3,0,None)
                if handle==ctypes.c_void_p(-1).value:handle=None;raise ctypes.WinError(ctypes.get_last_error())
                before_hash=sha(p);before=allocated(k,p);fmt=w.WORD(2);size=w.DWORD()
                if not k.DeviceIoControl(handle,0x9c040,ctypes.byref(fmt),2,None,0,ctypes.byref(size),None):raise ctypes.WinError(ctypes.get_last_error())
                after=allocated(k,p)
                if sha(p)!=before_hash or link_names(p)!=r['links']:raise RuntimeError('Compressed bytes/link names differ')
                result.update(passed=True,sha256=before_hash,links=r['links'],before_allocated=before,after_allocated=after,all_link_contents_exact=True)
                summary['applied']+=1;summary['allocated_saved']+=before-after
            except (OSError,ValueError) as exc:result.update(skipped=True,reason=str(exc));summary['skipped']+=1
            finally:
                if handle:k.CloseHandle(handle)
            log.write(json.dumps(result,ensure_ascii=False)+'\n')
            if i%100==0:log.flush();print(json.dumps({k:v for k,v in summary.items() if k not in ('free_before',)}),flush=True)
    summary.update(finished=time.time(),free_after=shutil.disk_usage('C:\\')._asdict());(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary),flush=True)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('plan');a.add_argument('cache_root');a.add_argument('previous_receipt');a.add_argument('output');a.add_argument('active_roots',nargs='+')
    a=sub.add_parser('apply');a.add_argument('output');a=p.parse_args()
    if a.command=='plan':prepare(a.cache_root,a.previous_receipt,a.output,a.active_roots)
    else:apply(a.output)
