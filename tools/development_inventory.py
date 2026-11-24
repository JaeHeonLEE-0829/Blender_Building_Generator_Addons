"""Read-only, junction-safe development inventory; no package or profile changes."""
from pathlib import Path
from collections import defaultdict
import argparse, gzip, json, os, shutil, stat, time


def files(root):
    """Use cached Windows directory metadata rather than a syscall per file."""
    pending = [os.fspath(root)]
    while pending:
        base = pending.pop()
        with os.scandir(base) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    yield entry.path, info


def inventory(roots, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    result = {'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
              'drives_before':{p:shutil.disk_usage(p)._asdict() for p in ('C:\\','D:\\')}, 'roots':[]}
    with gzip.open(destination/'inventory-files.jsonl.gz', 'wt', encoding='utf8', compresslevel=1) as out:
        for root in map(Path, roots):
            groups = defaultdict(lambda:[0,0]); extensions=defaultdict(lambda:[0,0])
            errors=[]; prefix=len(str(root))+1
            try:
                for path,info in files(root):
                    rel=path[prefix:]; group='/'.join(rel.replace('\\','/').split('/')[:3 if root.drive=='D:' else 2])
                    groups[group][0]+=info.st_size;groups[group][1]+=1
                    ext=os.path.splitext(path)[1].lower();extensions[ext][0]+=info.st_size;extensions[ext][1]+=1
                    out.write(json.dumps([path,info.st_size,info.st_mtime_ns,getattr(info,'st_file_attributes',0)],ensure_ascii=False)+'\n')
            except OSError as exc:errors.append(str(exc))
            row={'root':str(root),'bytes':sum(v[0] for v in groups.values()),'files':sum(v[1] for v in groups.values()),
                 'groups':dict(sorted(groups.items(),key=lambda q:q[1][0],reverse=True)),
                 'extensions':dict(sorted(extensions.items(),key=lambda q:q[1][0],reverse=True)), 'errors':errors}
            result['roots'].append(row)
            (destination/'inventory-roots.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
            print(json.dumps({k:v for k,v in row.items() if k!='groups'},ensure_ascii=False),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('destination');parser.add_argument('roots',nargs='+')
    args=parser.parse_args();inventory(args.roots,args.destination)
