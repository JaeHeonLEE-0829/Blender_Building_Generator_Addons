"""Run each Blender integration file in an isolated factory-startup process."""
import argparse
import json
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--blender',required=True,type=Path)
    parser.add_argument('--report',type=Path)
    options=parser.parse_args()
    if not options.blender.is_file():
        parser.error('Blender executable must exist')
    results=[]
    scripts=[ROOT/'tests/integration/run_blender.py',*sorted((ROOT/'tests/integration').glob('test_*.py'))]
    for script in scripts:
        started=time.monotonic()
        print('RUN '+script.name,flush=True)
        result=subprocess.run([str(options.blender),'--background','--factory-startup',
            '--python-exit-code','1','--python',str(script)],cwd=ROOT,capture_output=True,text=True,
            encoding='utf-8',errors='replace')
        entry={'script':script.name,'exit_code':result.returncode,'seconds':round(time.monotonic()-started,3),
               'output':result.stdout+result.stderr}
        results.append(entry)
        print(('PASS ' if result.returncode==0 else 'FAIL ')+script.name+' '+str(entry['seconds'])+'s',flush=True)
        if result.returncode:
            print(entry['output'],flush=True)
        if options.report:
            options.report.parent.mkdir(parents=True,exist_ok=True)
            options.report.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    if any(item['exit_code'] for item in results):
        raise SystemExit(1)
    print('All '+str(len(results))+' isolated Blender scripts passed',flush=True)


if __name__=='__main__':
    main()
