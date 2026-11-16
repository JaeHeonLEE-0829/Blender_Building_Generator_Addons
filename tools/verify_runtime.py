"""Run explicitly selected Blender integration files in isolated processes."""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]


def positive_timeout(value):
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError('timeout must be a positive finite number')
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError('timeout must be a positive finite number')
    return seconds


def stop_process_tree(process):
    """Bounded cleanup of this launch, never processes selected by name."""
    errors = []
    try:
        if os.name == 'nt':
            result = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if result.returncode:
                errors.append(f'taskkill exited {result.returncode}')
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except (OSError, subprocess.TimeoutExpired) as exc:
        errors.append(f'process-tree termination failed: {exc}')
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
            process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f'parent termination failed: {exc}')
    except OSError as exc:
        errors.append(f'parent wait failed: {exc}')
    return '; '.join(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--test', action='append', metavar='FILE',
                           help='run a discovered test file; repeat for several files')
    selection.add_argument('--all', action='store_true', help='run all discovered integration files')
    selection.add_argument('--list', action='store_true', help='list available files without starting Blender')
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--timeout', type=positive_timeout, default=300.0, metavar='SECONDS',
                        help='positive per-file timeout (default: 300 seconds)')
    parser.add_argument('--keep-going', action='store_true', help='continue after failed files')
    options = parser.parse_args()
    if options.list and options.report:
        parser.error('--report cannot be used with --list')
    run_id = uuid.uuid4().hex
    if not options.list:
        print('RUN_ID ' + run_id, flush=True)
        if options.report:
            options.report.parent.mkdir(parents=True, exist_ok=True)
            options.report.write_text('[]\n', encoding='utf-8')

    integration = ROOT / 'tests' / 'integration'
    pipeline = integration / 'run_blender.py'
    available = {}
    for script in [pipeline, *sorted(integration.glob('test_*.py'))]:
        resolved = script.resolve()
        if script.is_file() and resolved.parent == integration.resolve():
            available.setdefault(resolved, script)
    if not available:
        parser.error('no integration test files found')
    if options.list:
        for script in available.values():
            print(script.relative_to(ROOT).as_posix())
        return 0

    if options.all:
        if not pipeline.is_file() or pipeline.resolve() not in available:
            parser.error('--all requires tests/integration/run_blender.py')
        scripts = list(available.values())
    else:
        selected = {}
        for value in options.test:
            supplied = Path(value)
            candidate = integration / supplied if supplied.name == value else ROOT / supplied
            resolved = candidate.resolve()
            if resolved not in available:
                parser.error(f'unknown integration test: {value}; use --list')
            selected.setdefault(resolved, available[resolved])
        scripts = list(selected.values())
    if options.blender is None or not options.blender.is_file():
        parser.error('--blender must name an existing Blender executable')
    blender = options.blender.resolve()

    results = []
    for script in scripts:
        started = time.monotonic()
        print('RUN ' + script.name, flush=True)
        timed_out = False
        interrupted = False
        cleanup_error = ''
        try:
            with tempfile.TemporaryFile() as captured:
                process = subprocess.Popen(
                    [str(blender), '--background', '--factory-startup', '--python-exit-code', '1',
                     '--python', str(script)],
                    cwd=ROOT, stdout=captured, stderr=subprocess.STDOUT,
                    start_new_session=os.name == 'posix')
                try:
                    exit_code = process.wait(timeout=options.timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    exit_code = 124
                    cleanup_error = stop_process_tree(process)
                except KeyboardInterrupt:
                    interrupted = True
                    exit_code = 130
                    cleanup_error = stop_process_tree(process)
                captured.seek(0)
                output = captured.read().decode('utf-8', errors='replace')
            if timed_out:
                output += f'\nTimed out after {options.timeout:g} seconds.'
            if interrupted:
                output += '\nInterrupted; launched process cleanup requested.'
            if cleanup_error:
                output += '\nCleanup error: ' + cleanup_error
        except OSError as exc:
            exit_code = 126
            output = f'Blender execution or output capture failed: {exc}'
        entry = {'script': script.name, 'exit_code': exit_code,
                 'seconds': round(time.monotonic() - started, 3), 'output': output,
                 'run_id': run_id, 'selected_count': len(scripts)}
        if timed_out:
            entry['timed_out'] = True
        if interrupted:
            entry['cancelled'] = True
        if cleanup_error:
            entry['cleanup_error'] = cleanup_error
        results.append(entry)
        print(('PASS ' if exit_code == 0 else 'FAIL ') + script.name + ' ' +
              str(entry['seconds']) + 's', flush=True)
        if exit_code:
            print(output, flush=True)
        if options.report:
            options.report.parent.mkdir(parents=True, exist_ok=True)
            options.report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
        if interrupted or cleanup_error or (exit_code and not options.keep_going):
            remaining = len(scripts) - len(results)
            if remaining:
                print(f'Stopped after failure; {remaining} selected files not run.', flush=True)
            break
    if any(item['exit_code'] for item in results):
        return 130 if any(item.get('cancelled') for item in results) else 1
    print('All ' + str(len(results)) + ' selected Blender scripts passed', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
