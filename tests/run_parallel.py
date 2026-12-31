#!/usr/bin/env python3
"""Run the whole suite in parts that run at the same time, and prove that every test ran once.

    python tests/run_parallel.py [--jobs N] [--record] [FILE ...]

A part is one test file, or a slice of one that is long. Each part is a pytest of its own, with its own temporary
folder. The tests are counted before the run, and a test that gave no result, or gave two, fails the run. FILE is a
name under `tests/`; without one every file runs.

--record also writes what each test file used (tools/affected.py reads it). It needs Python 3.12 and `tools/`.

Exit status: 0 every test passed or was skipped; 1 a test failed or did not run; 2 nothing could be started.
"""
import argparse
import json
import os
import queue
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
PART_SECONDS = 30       # a file longer than this is cut
ALONE = ('test_schema_docker.py',)     # its tests list, and remove, the containers of every run of the kit: never cut
UNKNOWN_SECONDS = 1.5   # a test that was never timed here


class Part:
    """The pytest plugin of one part: keeps the tests from `first` to `last` of a file and notes how each ended."""

    def __init__(self, out, first=0, last=None):
        self.out, self.first, self.last, self.ended, self.items = Path(out), first, last, {}, []

    def pytest_configure(self, config):
        config.kit_part = True      # conftest judges skipped against passed for a whole run, not for a part
        if 'kit_trace' in sys.modules:      # conftest copies the whole kit for every part: no test's own use
            sys.modules['kit_trace'].forget()

    def pytest_collection_modifyitems(self, config, items):
        items[:] = items[self.first:self.last]
        self.items = [i.nodeid for i in items]

    def pytest_runtest_logreport(self, report):
        seconds, outcome, count = self.ended.get(report.nodeid, (0, 'passed', 0))
        if report.outcome != 'passed' and outcome != 'failed':
            outcome = report.outcome
        self.ended[report.nodeid] = (seconds + report.duration, outcome, count + (report.when == 'setup'))

    def pytest_sessionfinish(self):
        self.out.write_text(json.dumps({'items': self.items, 'ended': self.ended}), encoding='utf-8')


def run_part(out, first, last, args):
    """What a part's own process does."""
    import pytest
    sys.path.insert(0, str(REPO))       # as `python -m pytest` has it
    return int(pytest.main(args, plugins=[Part(out, first, last)]))


def remove(folder):
    def again(function, path, _):
        try:
            if function in (os.unlink, os.remove, os.rmdir):    # git writes its objects read-only, which Windows does not delete
                os.chmod(path, stat.S_IWRITE)
                function(path)
            elif os.path.isdir(path) and not os.path.islink(path):      # a folder a test left closed
                os.chmod(path, stat.S_IRWXU)
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass
    shutil.rmtree(folder, onerror=again)


def start(python, out, first, last, args, log):
    own = Path(str(out) + '.tmp')      # some tests look for what the kit left in the temporary folder of the machine
    own.mkdir()
    env = {**os.environ, **dict.fromkeys(('TMPDIR', 'TEMP', 'TMP'), str(own))}
    with open(log, 'wb') as said:
        return subprocess.run([str(python), str(Path(__file__).resolve()), '--part', str(out), str(first), str(last), *args],
                              cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT).returncode


def collect(room, files):
    """{file: [node id]} as pytest finds them, or None after saying why."""
    out, log = room / 'collected.json', room / 'collected.txt'
    code = start(sys.executable, out, 0, -1, ['--collect-only', '-q', '-p', 'no:cacheprovider',
                                              *(f'tests/{f}' for f in files or [''])], log)
    if code or not out.is_file():
        print(log.read_text(encoding='utf-8', errors='replace')[-3000:], file=sys.stderr)
        return None
    found = {}
    for node in json.loads(out.read_text(encoding='utf-8'))['items']:
        found.setdefault(node.split('::')[0].split('/')[-1], []).append(node)
    return found


def cut(found, seconds):
    """[(estimated seconds, file, first, last)], the longest first."""
    parts = []
    for name, nodes in found.items():
        first, total = 0, 0.0
        for i, node in enumerate(nodes):
            own = seconds.get(node, UNKNOWN_SECONDS)
            if i > first and name not in ALONE and total + own > PART_SECONDS:
                parts.append((total, name, first, i))
                first, total = i, 0.0
            total += own
        parts.append((total, name, first, len(nodes)))
    return sorted(parts, reverse=True)


def times_file():
    done = subprocess.run(['git', 'rev-parse', '--git-common-dir'], cwd=REPO, capture_output=True, text=True, encoding='utf-8')
    return (REPO / done.stdout.strip()).resolve() / 'kit-tests' / 'seconds.json' if done.returncode == 0 else None


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, AttributeError):
        return {}


def run(jobs, files, record):
    room = Path(tempfile.mkdtemp(prefix='kt-'))
    try:
        found = collect(room, files)
        if found is None:
            return 2
        times = times_file()
        seconds = read_json(times)
        parts = cut(found, seconds)
        wanted = sum(len(nodes) for nodes in found.values())
        recorder = None
        if record:
            sys.path.insert(0, str(REPO / 'tools'))
            import affected
            recorder = affected.Recorder(REPO, room, jobs)
        print(f'run-parallel: {wanted} tests of {len(found)} files in {len(parts)} parts, {jobs} at a time', flush=True)
        waiting, lock, ended, broken, clock = queue.Queue(), threading.Lock(), {}, [], time.monotonic()
        for number, part in enumerate(parts):
            waiting.put((number, part))

        def work(worker):
            while True:
                try:
                    if follow(worker):
                        return
                except Exception as exc:        # a part that could not start is a part that failed
                    with lock:
                        broken.append(('a part', 0, 0, exc))
                        print(f'== a part could not run: {type(exc).__name__}: {exc}', flush=True)

        def follow(worker):
            python = recorder.python(worker) if recorder else sys.executable
            while True:
                try:
                    number, (_, name, first, last) = waiting.get_nowait()
                except queue.Empty:
                    return True
                out, log, base = room / f'{number}.json', room / f'{number}.txt', room / str(number)
                if recorder:
                    recorder.begin(worker, name)
                code = start(python, out, first, last, ['-q', '--tb=short', '-p', 'no:cacheprovider',
                                                        f'--basetemp={base}', f'tests/{name}'], log)
                result = read_json(out)
                with lock:
                    for node, (took, outcome, count) in result.get('ended', {}).items():
                        ended.setdefault(node, []).extend([(took, outcome)] * count)
                    if code:
                        broken.append((name, first, last, code))
                        print(f'== {name}, tests {first + 1} to {last}: exit {code}\n'
                              + log.read_text(encoding='utf-8', errors='replace')[-6000:], flush=True)
                remove(base)
                # The bash of git on Windows takes /tmp from the first of its processes alive, which can belong to another part:
                # with that folder gone every later one prints a warning. It goes with `room` at the end.
                if os.name != 'nt':
                    remove(Path(str(out) + '.tmp'))

        threads = [threading.Thread(target=work, args=(i,)) for i in range(jobs)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        nodes = [n for all_of in found.values() for n in all_of]
        lost = [n for n in nodes if len(ended.get(n, [])) != 1]
        count = {o: sum(e[0][1] == o for e in ended.values() if e) for o in ('passed', 'failed', 'skipped')}
        for node in lost[:20]:
            print(f'run-parallel: {len(ended.get(node, []))} results, not 1: {node}')
        failed = sorted(n for n, e in ended.items() if any(o == 'failed' for _, o in e))
        for node in failed:
            print(f'FAILED {node}')
        little = not files and count['skipped'] > count['passed']
        if little:
            print('run-parallel: more tests were skipped than ran: this run proves almost nothing')
        if times:
            times.parent.mkdir(exist_ok=True)
            seconds.update({n: round(e[0][0], 2) for n, e in ended.items() if e})
            times.write_text(json.dumps(seconds), encoding='utf-8')
        good = not (broken or lost or failed or little)
        if recorder:
            bad = {n.split('::')[0].split('/')[-1] for n in lost + failed} | {b[0] for b in broken}
            took = {name: sum(ended[n][0][0] for n in all_of if ended.get(n)) for name, all_of in found.items()}
            print(recorder.save({n: s for n, s in took.items() if n not in bad}, good and not files))
        print(f"run-parallel: {'passed' if good else 'FAILED'}: {count['passed']} passed, {count['failed']} failed, "
              f"{count['skipped']} skipped, {len(lost)} without one result, of {wanted}, in {time.monotonic() - clock:.0f} s")
        return 0 if good else 1
    finally:
        remove(room)


def main():
    if sys.argv[1:2] == ['--part']:
        first, last = int(sys.argv[3]), int(sys.argv[4])
        return run_part(sys.argv[2], first, None if last < 0 else last, sys.argv[5:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('TEST_JOBS') or min(10, max(1, (os.cpu_count() or 2) // 2))))
    ap.add_argument('--record', action='store_true', help='also write what each test file used')
    ap.add_argument('files', nargs='*', metavar='FILE')
    args = ap.parse_args()
    if args.record and sys.version_info < (3, 12):
        ap.error('--record needs Python 3.12')
    return run(max(1, args.jobs), [Path(f).name for f in args.files], args.record)


if __name__ == '__main__':
    sys.exit(main())
