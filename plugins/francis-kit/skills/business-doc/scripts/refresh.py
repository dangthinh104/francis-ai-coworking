#!/usr/bin/env python3
"""Refresh a project's business document between closes: re-point the code citations whose cited text only
moved, pin each page at HEAD and render it again with archify (spec 039).

Usage: refresh.py [--root DIR]

A page that holds a broken citation (a verdict of cite_refs.py other than `ok` and `moved`) is left as it
was, and each broken citation is printed with the steps, rules, moves or diagram that cite it. Every other
page gets the lines where its moved citations are now, in its `.archify.md` and its diagram files, the end
of a range shifted with its start, then `repo_revision` and the revision of its diagram files set to HEAD,
and a new HTML. Nothing else of a page changes: no step, rule, move or citation is added, removed or
reworded.

Nothing is written, and every case is named, where a page cannot be read, a cited file is uncommitted, a
requirement was added since the pages were written, archify is not installed (node not usable, not found,
below 18 or of no version, or archify's entry script not found: the preflight's message, 040/FR-009), there
is no docs/business/ or no commit, a file to write is a symlink or lies below one, or archify fails to render a
page. The files are written beside their targets first and then each replaced in one step.

Where archify's version is below 3.3.4 or cannot be read, a warning line comes first and the refresh renders
with that archify (040/FR-003).

Exit 2 where nothing could be read, archify is not installed, a file to write is a symlink, a render fails or
the refresh broke; else 1 where a page holds a broken citation, a cited file is uncommitted or a requirement
was added; else 0.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import business_check
    import preflight
except Exception as exc:  # what the refresh reads with is broken: nothing was done
    print(f'refresh.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
    sys.exit(2)

cite_refs = business_check.cite_refs
BROKEN = cite_refs._FAILING


def judge(page, repo):
    """A cite_refs Finding for every code citation of a page; `diagram` is `@source <id>` or the diagram file."""
    found = []
    for _, cite, pin, where in business_check.code_citations(page):
        verdict, new_line, detail = business_check.judged(cite, pin, repo)
        found.append(cite_refs.Finding(where, cite_refs._norm(cite['path']), cite.get('line'), cite.get('end_line'),
                                       str(cite.get('label', '')), verdict, new_line, detail))
    return found


def citing(page, where):
    """What cites one code citation: the steps, rules and moves of a `@source`, or the diagram of a file."""
    if not where.startswith('@source '):
        return [f'the diagram {where}']
    sid = where.split(' ', 1)[1]
    return [what for what, cited in page.items if sid in cited] or ['no step, rule or move']


def broken_lines(name, page, findings):
    return [f'{name}: {f.verdict}: {f.diagram.removeprefix("@source ")}, {f.where}'
            + (f' ({f.detail})' if f.detail else '') + f'; cited by {", ".join(citing(page, f.diagram))}'
            for f in findings if f.verdict in BROKEN]


def range_of(finding, written):
    """`lines=` of a moved citation, written as it was (`N` or `N:M`), its end shifted with its start as
    `cite_refs.py --fix` shifts it."""
    if finding.end_line is None or ':' not in written:
        return str(finding.new_line)
    return f'{finding.new_line}:{int(finding.end_line) + finding.shift}'


def value_span(raw, key):
    """Where the value of the argument `key` is in a directive's arguments, as archify reads them: (start, end),
    its quotes included, or None. Words inside a quoted value are never taken for an argument."""
    at = 0
    while at < len(raw):
        if raw[at].isspace():
            at += 1
            continue
        token = business_check.TOKEN.match(raw, at)
        name, at = token.group(1), token.end()
        if not token.group(2):
            continue
        start = at
        if raw[at:at + 1] in ('"', "'"):
            _, at = business_check.quoted(raw, at, name)
        else:
            at = business_check.VALUE.match(raw, at).end()
        if name == key:
            return start, at
    return None


def with_value(body, key, value):
    """A directive line with the value of one argument replaced, every other byte kept."""
    stripped = body.lstrip()
    match = business_check.DIRECTIVE.match(stripped.rstrip())
    if not match or match.group(2) is None:
        return body
    offset = len(body) - len(stripped) + match.start(2)
    span = value_span(match.group(2), key)
    if span is None:
        return body
    return body[:offset + span[0]] + value + body[offset + span[1]:]


def new_source(page, moved, head):
    """The page's source with its moved `lines=` and its `repo_revision` changed, every other byte kept."""
    out = []
    for line in page.data.decode('utf-8').splitlines(keepends=True):
        body = line.rstrip('\r\n')
        ending = line[len(body):]
        match = business_check.DIRECTIVE.match(body.strip())
        if match and match.group(1) == 'meta':
            body = with_value(body, 'repo_revision', head)
        elif match and match.group(1) == 'source':
            bare, args = business_check.arguments(match.group(2) or '')
            finding = moved.get(f'@source {bare[0]}') if bare else None
            body = with_value(body, 'lines', range_of(finding[0], args['lines'])) if finding else body
        out.append(body + ending)
    return ''.join(out).encode('utf-8')


def new_diagram(source, target, findings, head):
    """The diagram file written at `target`, in its own layout, its moved lines and its pin changed."""
    shutil.copy2(source, target)
    data = cite_refs._load(target)
    moved = {(f.path, f.line): f for f in findings if f.verdict == cite_refs.MOVED}
    for cite in cite_refs._iter_sources(data):
        found = moved.get((cite_refs._norm(cite['path']), cite.get('line')))
        if found:
            cite['line'] = found.new_line
            if cite.get('end_line') is not None:
                cite['end_line'] = int(cite['end_line']) + found.shift
    if business_check.revision_of(data):
        data['meta']['repository']['revision'] = head
    cite_refs._dump(target, data)


def is_current(page, findings, head):
    pinned = business_check.pins(page) == {head}
    return pinned and not any(f.verdict == cite_refs.MOVED for f in findings) and not business_check.judge_html(page)


def html_of(rel):
    return rel.with_name(rel.name[:-len(business_check.SUFFIX)] + '.html')


def written(page, business):
    """The files of a page, relative to docs/business/: its source, its HTML and its diagram files."""
    rel = page.path.relative_to(business)
    return [rel, html_of(rel)] + [rel.parent / name for _, name, _, data in page.diagrams if data]


def stage(page, findings, head, folder, business):
    """Write the refreshed source and diagram files of one page into the staging folder, at its place there."""
    moved = {}
    for f in findings:
        if f.verdict == cite_refs.MOVED:
            moved.setdefault(f.diagram, []).append(f)
    rel = page.path.relative_to(business)
    (folder / rel).parent.mkdir(parents=True, exist_ok=True)
    (folder / rel).write_bytes(new_source(page, moved, head))
    for _, name, path, data in page.diagrams:
        if data:
            target = folder / rel.parent / name
            target.parent.mkdir(parents=True, exist_ok=True)
            new_diagram(path, target, [f for f in findings if f.diagram == name], head)


def render(archify, folder, rel, repo):
    """None where archify rendered the page, else its diagnostic."""
    html = folder / html_of(rel)
    node = preflight.find_program('node')       # never one in the current directory, as Windows would
    done = subprocess.run([node, str(archify / preflight.ENTRY), 'finalize', 'explainer', str(folder / rel),
                           str(html), '--repo-root', str(repo), '--out-dir', str(folder / '.receipts'), '--json'],
                          capture_output=True, text=True, encoding='utf-8', errors='replace',
                          stdin=subprocess.DEVNULL)
    try:
        receipt = json.loads(done.stdout)
    except ValueError:
        receipt = {}
    if done.returncode == 0 and receipt.get('ok') and html.is_file():
        return None
    said = [d.get('message', '') for d in receipt.get('diagnostics', []) if isinstance(d, dict)]
    return '; '.join(said[:3]) or (done.stderr.strip().splitlines() or [f'exit {done.returncode}'])[-1]


def through_link(target, business):
    """Whether writing `target` would go through a symlink: the file itself or a folder below docs/business/."""
    path = target
    while path != business:
        if path.is_symlink():
            return True
        path = path.parent
    return business.is_symlink()


def put_in_place(files):
    """Write every (staged file, target) beside its target first, then replace each in one step: an
    interrupted write leaves the old files and no leftover."""
    ready = []
    try:
        for staged, target in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix='.kit-', suffix='.tmp')
            ready.append((tmp, target))
            with os.fdopen(fd, 'wb') as fh:
                fh.write(staged.read_bytes())
        for tmp, target in ready:
            os.replace(tmp, target)
    finally:
        for tmp, _ in ready:
            if os.path.exists(tmp):
                os.unlink(tmp)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except Exception as exc:  # a crash writes nothing and is never a verdict
        print(f'refresh.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', type=Path, default=Path('.'), help='project root (default: .)')
    root = ap.parse_args(argv).root.resolve()
    business = root / 'docs' / 'business'
    fatal, stopped = [], []                      # cases of exit 2, and of exit 1, each a line to print
    problem = preflight.archify_problem(root)     # node not usable, or no entry script (040/FR-009)
    if problem:
        fatal.append(problem)
    else:
        warning = preflight.version_warning(preflight.archify_dir(root))
        if warning:                              # an old or unknown archify still renders (040/FR-003)
            print(warning)
    repo = business_check.git_root(root)
    if repo is not None:
        cite_refs.REPO_ROOT = repo
    head = cite_refs._head() if repo and cite_refs._rev_exists('HEAD') else ''
    if repo is None or not business.is_dir() or not head:
        fatal.append(f'{root} is not inside a git repository' if repo is None else
                     'no docs/business/: nothing to refresh' if not business.is_dir() else
                     'the repository has no commit yet: commit the pages first, then run the refresh')
        return report(fatal, stopped, [], 0)
    pages, unread = business_check.read_pages(business)
    fatal += [f'{path.relative_to(root).as_posix()}: cannot be read: {why}' for path, why in unread.items()]
    judged = {path: judge(page, repo) for path, page in pages.items()}
    every = [f for found in judged.values() for f in found]
    stopped += [f'{path}: cited by a page and not committed: {cite_refs.COMMIT_FIRST}'
                for path in cite_refs._blocked(every)]
    index = (business / ('index' + business_check.SUFFIX)).relative_to(root).as_posix()
    stopped += [f'{index}: {line}' for line in business_check.judge_added(root, pages)]
    broken = []
    for path, page in pages.items():
        broken += broken_lines(path.relative_to(root).as_posix(), page, judged[path])
    if fatal or stopped:
        return report(fatal, stopped, broken, 0)
    todo = [page for path, page in pages.items() if not any(f.verdict in BROKEN for f in judged[path])
            and not is_current(page, judged[path], head)]
    linked = sorted({(business / rel).relative_to(root).as_posix() for page in todo
                     for rel in written(page, business) if through_link(business / rel, business)})
    if linked:
        fatal += [f'{name}: is a symlink, or lies below one: the refresh does not write through it' for name in linked]
        return report(fatal, stopped, broken, 0)
    fatal += write(todo, judged, head, repo, business, root)
    return report(fatal, stopped, broken, 0 if fatal else len(todo))


def write(todo, judged, head, repo, business, root):
    """Stage, render and only then copy every page to refresh; the render failures, where nothing is copied."""
    archify = preflight.archify_dir(root)
    folder = Path(tempfile.mkdtemp(prefix='kit-refresh-'))
    try:
        failed = []
        for page in todo:
            stage(page, judged[page.path], head, folder, business)
            said = render(archify, folder, page.path.relative_to(business), repo)
            if said:
                failed.append(f'{page.path.relative_to(root).as_posix()}: archify failed to render it: {said}')
        if not failed:
            put_in_place([(folder / rel, business / rel) for page in todo for rel in written(page, business)])
        return failed
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def report(fatal, stopped, broken, refreshed):
    for line in fatal + stopped + broken:
        print(line)
    if fatal or stopped:
        print('refresh: nothing was written')
    else:
        print(f'refresh: {refreshed} page(s) refreshed' + (f', {len(broken)} broken citation(s) left as they were'
                                                          if broken else ''))
    return 2 if fatal else 1 if stopped or broken else 0


if __name__ == '__main__':
    sys.exit(main())
