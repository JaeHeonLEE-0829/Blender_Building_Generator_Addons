"""Run each Blender integration file in an isolated factory-startup process."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def record_result(path, entry, previous_size):
    """Keep a readable JSON array after each script, writing each entry once."""
    encoded=json.dumps([entry],ensure_ascii=False,indent=2).replace('\n',os.linesep).encode('utf-8')
    closing=os.linesep.encode('ascii')+b']'
    if previous_size is None:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(encoded)
        return len(encoded)
    with path.open('r+b') as stream:
        stream.seek(0,2)
        if stream.tell()!=previous_size:
            raise ValueError('Report changed during the test run: '+str(path))
        stream.seek(-len(closing),2)
        if stream.read()!=closing:
            raise ValueError('Report closing delimiter changed: '+str(path))
        start=previous_size-len(closing)
        stream.seek(start)
        try:
            stream.write(b','+encoded[1:])
            stream.flush()
        except BaseException:
            stream.seek(start)
            stream.write(closing)
            stream.truncate()
            raise
        return stream.tell()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--blender',type=Path)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--only',nargs='+',metavar='SCRIPT',
                        help='Run these integration scripts together in the given order. Accepts filenames or stems.')
    parser.add_argument('--list',action='store_true',help='List selected scripts without starting Blender')
    options=parser.parse_args()
    scripts=[ROOT/'tests/integration/run_blender.py',*sorted((ROOT/'tests/integration').glob('test_*.py'))]
    if options.only:
        by_name={name:path for path in scripts for name in (path.name,path.stem)}
        unknown=[name for name in options.only if name not in by_name]
        if unknown:
            parser.error('Unknown integration script: '+', '.join(unknown))
        scripts=list(dict.fromkeys(by_name[name] for name in options.only))
    if options.list:
        for script in scripts:
            print(script.name)
        return
    if not options.blender or not options.blender.is_file():
        parser.error('Blender executable must exist')
    failures=0
    report_size=None
    for script in scripts:
        started=time.monotonic()
        print('RUN '+script.name,flush=True)
        result=subprocess.run([str(options.blender),'--background','--factory-startup',
            '--python-exit-code','1','--python',str(script)],cwd=ROOT,capture_output=True,text=True,
            encoding='utf-8',errors='replace')
        entry={'script':script.name,'exit_code':result.returncode,'seconds':round(time.monotonic()-started,3),
               'output':result.stdout+result.stderr}
        print(('PASS ' if result.returncode==0 else 'FAIL ')+script.name+' '+str(entry['seconds'])+'s',flush=True)
        if result.returncode:
            failures+=1
            print(entry['output'],flush=True)
        if options.report:
            report_size=record_result(options.report,entry,report_size)
    if failures:
        raise SystemExit(1)
    print(('Selected ' if options.only else 'All ')+str(len(scripts))+' isolated Blender scripts passed',flush=True)


if __name__=='__main__':
    main()
