#!/usr/bin/env python3
"""Check a project's business document (docs/business/) against its specs, its code and its HTML.

Usage: business_check.py [--root DIR]

Reads each `*.archify.md` page under `<root>/docs/business/`, the diagram files it names and the
hashes archify recorded in its HTML; runs neither archify nor node. One line per finding,
`<page>: <kind>: <what>`, where the kind is one of:

  ok is no finding; moved, changed, lost, file gone, past eof, ambiguous, weak anchor
                      a code citation, judged as cite_refs.py judges it; here `moved` is a finding
  not in force        a requirement citation whose id is not a requirement in force (in_force.py)
  no requirement citation, no code found
                      a flow step (a row of `@steps`), a business rule (a row of a `@list` whose id
                      starts with `rules`) or a move (a row of a `@comparison` whose id starts with
                      `moves`: an object not drawn, the state it leaves, the state it reaches, and
                      when) that cites no requirement, or no code
  pin mismatch        a diagram file pinned at another commit than the page's `repo_revision`
  no repo_url         the page's `@meta` holds no `repo_url`
  HTML missing, HTML out of date
                      the `.html` of the page is not there, or its recorded hash of the source or
                      of a diagram file is not that of the file in the working tree, read with
                      either line ending
  over the size       more than 8 flows, 30 business rules (the moves not counted) or 3 state
                      diagrams on a capability page, or more than 4 native diagrams on any page
  requirement added   of the index page: an id that a living spec declares, not marked removed, as
                      committed at HEAD, that no living spec declared at the commit the index page is
                      pinned at, and that no requirement citation of a page that can be read names:
                      a close that did not write the document again (spec 039)

A page that cannot be read (its source does not parse, its `@meta` holds no `repo_revision`, or a
commit it is pinned at is not in this clone) is named with the reason, after which the other pages
are still checked. Exit 0 with no finding, 1 with a finding, 2 when there is no docs/business/,
a page cannot be read, or the check broke.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / 'map-project' / 'scripts'))
sys.path.insert(0, str(HERE.parents[1] / 'kit-init' / 'scripts'))
try:
    import cite_refs
    import in_force
    import kit_programs
except Exception as exc:  # what the check reads with is broken: nothing was checked (036/FR-009)
    print(f'business_check.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
    sys.exit(2)

NATIVE = {'architecture', 'workflow', 'sequence', 'dataflow', 'lifecycle', 'erd', 'class', 'tree', 'timeline',
          'waterfall'}
MAX_FLOWS, MAX_RULES, MAX_STATES, MAX_NATIVE = 8, 30, 3, 4
DIRECTIVE = re.compile(r'^@([a-z][a-z-]*)(?:\s+(.*))?$')
ROWS_END = re.compile(r'^(?:#{1,2}\s|@)')                  # where archify stops reading a directive's rows
TOKEN, VALUE = re.compile(r'([^\s=]+)(=)?'), re.compile(r'\S*')
CITED = re.compile(r'\[[^\]]*\]\(source:([^)\s]*)\)')
REQUIREMENT = re.compile(rf'^(\d{{3}}/{in_force.kit_spec.ID})')
LINES = re.compile(r'\d+(?::\d+)?')
REVISION = re.compile(r'[0-9a-f]{40}')
MANIFEST = re.compile(r'<script type="application/json" id="explainer-manifest">(.*?)</script>', re.S)
SUFFIX = '.archify.md'


class Unreadable(Exception):
    """A page that cannot be read, and why."""


@dataclass
class Page:
    path: Path
    data: bytes
    meta: dict
    sources: dict                                   # @source id -> its arguments
    items: list = field(default_factory=list)       # (what, cited ids): each flow step and business rule
    flows: int = 0
    diagrams: list = field(default_factory=list)    # (type, file name, path, JSON), the last three None inline


def quoted(raw, at, key):
    """The value of a quoted argument opening at `at`, and where it ends; only the quote and `\\` are escaped."""
    quote, value, at = raw[at], '', at + 1
    while at < len(raw):
        char = raw[at]
        if char == quote:
            if at + 1 < len(raw) and not raw[at + 1].isspace():
                raise Unreadable(f'the argument after {key} is not separated by a space')
            return value, at + 1
        if char == '\\' and raw[at + 1:at + 2] in (quote, '\\'):
            at += 1
        value += raw[at]
        at += 1
    raise Unreadable(f'the value of {key} is not closed')


def arguments(raw):
    """(bare words, {key: value}) of a directive line, read as archify reads them."""
    bare, found, at = [], {}, 0
    while at < len(raw):
        if raw[at].isspace():
            at += 1
            continue
        token = TOKEN.match(raw, at)
        if not token:
            raise Unreadable(f'cannot parse the arguments {raw[at:at + 40]!r}')
        key, at = token.group(1), token.end()
        if not token.group(2):
            bare.append(key)
            continue
        if key in found:
            raise Unreadable(f'the argument {key} is given twice')
        if raw[at:at + 1] in ('"', "'"):
            found[key], at = quoted(raw, at, key)
        else:
            end = VALUE.match(raw, at).end()
            found[key], at = raw[at:end], end
    return bare, found


def blocks(text):
    """[(name, bare words, arguments, [row])] of the directives of a source: a directive's rows are the
    lines after it up to a blank line, a `#` or `##` heading or another directive, as archify reads them."""
    found, rows = [], None
    for line in text.split('\n'):
        stripped = line.strip()
        match = DIRECTIVE.match(stripped)
        if match:
            rows = []
            found.append((match.group(1), *arguments(match.group(2) or ''), rows))
        elif rows is not None and stripped and not ROWS_END.match(stripped):
            rows.append(stripped)
        else:
            rows = None
    return found


def cells(row):
    """The cells of a row, as archify splits them: one bar at each end is optional, `\\|` is a bar in a
    cell, and a bar inside backticks splits nothing."""
    value = row.strip()
    value = value[1:] if value.startswith('|') else value
    if value.endswith('|') and not re.search(r'(^|[^\\])(\\\\)*\\\|$', value):
        value = value[:-1]
    found, cell, code, at = [], '', False, 0
    while at < len(value):
        char = value[at]
        if char == '\\' and value[at + 1:at + 2] in ('|', '\\'):
            cell, at = cell + value[at + 1], at + 2
            continue
        code = not code if char == '`' else code
        if char == '|' and not code:
            found.append(cell.strip())
            cell = ''
        else:
            cell += char
        at += 1
    if code:
        raise Unreadable(f'a row holds inline code that is not closed: {row[:40]!r}')
    return found + [cell.strip()]


def read_diagram(page_path, name):
    if Path(name).is_absolute() or PurePosixPath(name).is_absolute() or '..' in re.split(r'[\\/]', name):
        raise Unreadable(f'the diagram file {name} is not beside the page')
    path = page_path.parent / name
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise Unreadable(f'the diagram file {name} cannot be read ({type(exc).__name__})') from None
    if not isinstance(data, dict) or cite_refs._malformed(data):
        raise Unreadable(f'the diagram file {name} is not a diagram: {cite_refs._malformed(data) or "not an object"}')
    return name, path, data


def parse(path):
    """The page of a source, or Unreadable."""
    try:
        data = path.read_bytes()
        text = data.decode('utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise Unreadable(f'the source cannot be read as UTF-8 ({type(exc).__name__})') from None
    page = Page(path, data, {}, {})
    for name, bare, args, rows in blocks(text):
        if name == 'meta':
            page.meta.update(args)
        elif name == 'source':
            if not bare:
                raise Unreadable('a @source has no id')
            page.sources[bare[0]] = args
            if 'lines' in args:
                line_range(bare[0], args)
        elif name == 'steps':
            page.flows += 1
            page.items += [(f'step {c[0]} "{c[1] if len(c) > 1 else ""}"', CITED.findall(r))
                           for r in rows for c in [cells(r)]]
        elif name == 'list' and str(args.get('id', '')).startswith('rules'):
            page.items += [(f'rule "{CITED.sub("", cells(r)[0])[:60]}"', CITED.findall(r)) for r in rows]
        elif name == 'comparison' and str(args.get('id', '')).startswith('moves'):
            page.items += [(f'move "{move_name(cells(r))}"', CITED.findall(r)) for r in rows]
        elif name == 'diagram':
            if not bare or bare[0] not in NATIVE:
                raise Unreadable('a @diagram names no diagram type')
            page.diagrams.append((bare[0], *(read_diagram(path, args['source']) if 'source' in args else (None,) * 3)))
        elif name in NATIVE:
            page.diagrams.append((name, None, None, None))
    undeclared = sorted(set(CITED.findall(text)) - set(page.sources))
    if undeclared:
        raise Unreadable(f'it cites a source it does not declare: {", ".join(undeclared)}')
    if not REVISION.fullmatch(str(page.meta.get('repo_revision', ''))):
        raise Unreadable('its @meta holds no repo_revision')
    return page


def move_name(row):
    """`<object>: <state> to <state>` of a row of the table of the moves."""
    return f'{row[0]}: {row[1]} to {row[2]}' if len(row) > 2 else CITED.sub('', row[0])[:60]


def line_range(sid, args):
    """The citation of a `@source` with a path and a line range, or Unreadable where the range is not one."""
    first, _, last = str(args['lines']).partition(':')
    if not LINES.fullmatch(str(args['lines'])):
        raise Unreadable(f'the lines of @source {sid} are not a line range: {args["lines"]!r}')
    cite = {'path': str(args.get('path', '')), 'line': int(first), 'end_line': int(last or first)}
    why = cite_refs._malformed({'sources': [cite]})
    if why:
        raise Unreadable(f'@source {sid}: {why}')
    return cite


def revision_of(data):
    try:
        rev = data['meta']['repository']['revision']
    except (KeyError, TypeError):
        return None
    return rev if isinstance(rev, str) else None


def pins(page):
    """Every commit the page and its diagram files are pinned at."""
    found = {page.meta['repo_revision']}
    return found | {revision_of(data) for *_, data in page.diagrams if data and revision_of(data)}


def code_citations(page):
    """[(name, citation, commit, where)] of the page's `@source` lines with a line range and of its diagram
    files; `where` is `@source <id>` or the diagram file's name."""
    found = []
    for sid, args in page.sources.items():
        if 'path' in args and 'lines' in args:
            found.append((sid, line_range(sid, args), page.meta['repo_revision'], f'@source {sid}'))
    for _, name, _, data in page.diagrams:
        if data:
            rev = revision_of(data) or page.meta['repo_revision']
            found += [(f'{name} {c.get("label", "")}'.strip(), c, rev, name) for c in cite_refs._iter_sources(data)]
    return found


def judged(cite, rev, repo):
    """cite_refs.py's verdict of one citation against the working tree: (verdict, the line where the cited
    text is now, detail)."""
    path = cite_refs._norm(cite['path'])
    if Path(path).is_absolute() or not (repo / path).resolve().is_relative_to(repo.resolve()):
        return cite_refs.FILE_GONE, None, 'the path leaves the repository'
    on_disk = repo / path
    current = cite_refs._read_lines(on_disk) if on_disk.is_file() else None
    return cite_refs._judge(cite, cite_refs._git_show(rev, path), current)


def verdict(cite, rev, repo):
    found, _, detail = judged(cite, rev, repo)
    return found, detail


def judge_code(page, repo):
    findings = []
    for name, cite, rev, _ in code_citations(page):
        found, detail = verdict(cite, rev, repo)
        if found != cite_refs.OK:
            where = f'{cite["path"]}:{cite.get("line")}' if cite.get('line') else cite['path']
            findings.append(f'{found}: {name}, {where}' + (f' ({detail})' if detail else ''))
    return findings


def requirement_citations(page):
    """{source id: requirement id} of the page's `@source` lines with no path whose title opens with an id."""
    found = {}
    for sid, args in page.sources.items():
        match = REQUIREMENT.match(str(args.get('title', '')))
        if 'path' not in args and match:
            found[sid] = match.group(1)
    return found


def judge_requirements(page, force):
    return [f'not in force: {rid} ({sid})' for sid, rid in requirement_citations(page).items() if rid not in force]


def judge_items(page):
    required, code = set(requirement_citations(page)), {name for name, _, _, _ in code_citations(page)}
    findings = []
    for what, cited in page.items:
        if not required & set(cited):
            findings.append(f'no requirement citation: {what}')
        if not code & set(cited):
            findings.append(f'no code found: {what}')
    return findings


def judge_pins(page):
    findings = [] if page.meta.get('repo_url') else ["no repo_url: the page's @meta holds no repo_url"]
    pin = page.meta['repo_revision']
    for _, name, _, data in page.diagrams:
        rev = revision_of(data) if data else None
        if rev and rev != pin:
            findings.append(f'pin mismatch: {name} is pinned at {rev[:8]}, the page at {pin[:8]}')
        elif data and not rev and any(cite_refs._iter_sources(data)):
            findings.append(f'pin mismatch: {name} cites code and is pinned at no commit')
    return findings


def recorded(html):
    """(source hash, {diagram file: hash}) archify wrote into the page, or None."""
    match = MANIFEST.search(html)
    try:
        manifest = json.loads(match.group(1)) if match else None
    except ValueError:
        return None
    if not isinstance(manifest, dict) or not isinstance(manifest.get('sourceSha256'), str):
        return None
    files = {cite_refs._norm(d['relativePath']): d.get('sha256') for d in manifest.get('dependencies') or []
             if isinstance(d, dict) and d.get('kind') == 'diagram-spec' and isinstance(d.get('relativePath'), str)}
    return manifest['sourceSha256'], files


def same_text(recorded_hash, data):
    """The bytes archify hashed, or the same text checked out with the other line endings: git's
    `core.autocrlf` changes them on checkout, and a CRLF checkout of the same text is the same file."""
    lf = data.replace(b'\r\n', b'\n')
    return recorded_hash in {hashlib.sha256(body).hexdigest() for body in (data, lf, lf.replace(b'\n', b'\r\n'))}


def judge_html(page):
    html = page.path.with_name(page.path.name[:-len(SUFFIX)] + '.html')
    if not html.is_file():
        return [f'HTML missing: {html.name}']
    found = recorded(html.read_text(encoding='utf-8', errors='replace'))
    if found is None:
        return [f'HTML out of date: {html.name} records no hash of its source']
    source, files = found
    stale = [] if same_text(source, page.data) else [page.path.name]
    for _, name, path, _ in page.diagrams:
        if path and not same_text(files.get(cite_refs._norm(name)), path.read_bytes()):
            stale.append(name)
    return [f'HTML out of date: {html.name} was rendered from another {", ".join(stale)}'] if stale else []


def judge_size(page):
    native = len(page.diagrams)
    found = [('native diagrams', native, MAX_NATIVE)]
    if page.path.name != 'index' + SUFFIX:
        states = sum(1 for kind, *_ in page.diagrams if kind == 'lifecycle')
        rules = sum(1 for what, _ in page.items if what.startswith('rule '))
        found += [('flows', page.flows, MAX_FLOWS), ('business rules', rules, MAX_RULES),
                  ('state diagrams', states, MAX_STATES)]
    return [f'over the size: {n} {what} ({limit} at most)' for what, n, limit in found if n > limit]


def load_page(path):
    """The page of a source whose every pin is in this clone, or Unreadable."""
    page = parse(path)
    missing = sorted(rev for rev in pins(page) if not cite_refs._rev_exists(rev))
    if missing:
        raise Unreadable(f'it is pinned at {missing[0][:8]}, which is not in this clone: fetch it, '
                         f'or deepen a shallow clone')
    return page


def check_page(page, repo, force):
    """The findings of one page."""
    return (judge_code(page, repo) + judge_requirements(page, force) + judge_items(page) + judge_pins(page)
            + judge_html(page) + judge_size(page))


def read_pages(business):
    """({path: page}, {path: why}) of every page under docs/business/: read, or not."""
    pages, unread = {}, {}
    for path in sorted(business.rglob('*' + SUFFIX)):
        try:
            pages[path] = load_page(path)
        except Unreadable as exc:
            unread[path] = str(exc)
    return pages, unread


def living_ids_at(root, rev):
    """The ids the living specs declare, not marked removed, as committed at `rev`. Git is run in the project
    root and given paths relative to it, so neither a drive mapped by subst nor a junction is compared."""
    listed = subprocess.run([kit_programs.git(), 'ls-tree', '-r', '--name-only', rev, '--', 'specs/_living'], cwd=root,
                            capture_output=True, text=True, encoding='utf-8')
    ids = set()
    for name in listed.stdout.splitlines() if listed.returncode == 0 else []:
        if name.count('/') == 3 and name.endswith('/spec.md'):
            blob = subprocess.run([kit_programs.git(), 'cat-file', 'blob', f'{rev}:./{name}'], cwd=root, capture_output=True)
            ids |= in_force.living_ids(blob.stdout.decode('utf-8', errors='replace'))
    return ids


def judge_added(root, pages):
    """The findings of the index page: each requirement added since the page was written (spec 039)."""
    index = pages.get(root / 'docs' / 'business' / ('index' + SUFFIX))
    if index is None:
        return []
    cited = {rid for page in pages.values() for rid in requirement_citations(page).values()}
    added = living_ids_at(root, 'HEAD') - living_ids_at(root, index.meta['repo_revision']) - cited
    return [f'requirement added: {rid} is declared in a living spec since the page was written, and no page '
            f'cites it: run the business-doc skill to write it' for rid in sorted(added)]


def git_root(root):
    done = subprocess.run([kit_programs.git(), 'rev-parse', '--show-toplevel'], cwd=root, capture_output=True, text=True,
                          encoding='utf-8')
    return Path(done.stdout.strip()) if done.returncode == 0 else None


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except Exception as exc:  # a crash is "nothing was checked", never a finding
        print(f'business_check.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', type=Path, default=Path('.'), help='project root (default: .)')
    root = ap.parse_args(argv).root.resolve()
    business = root / 'docs' / 'business'
    if not business.is_dir():
        print('no docs/business/: nothing to check')
        return 2
    repo = git_root(root)
    if repo is None:
        print(f'{root} is not inside a git repository: nothing to check')
        return 2
    cite_refs.REPO_ROOT = repo
    force = in_force.in_force(root)
    pages, unread = read_pages(business)
    added = judge_added(root, pages)
    findings = 0
    for path in sorted([*pages, *unread]):
        name = path.relative_to(root).as_posix()
        if path in unread:
            print(f'{name}: cannot be read: {unread[path]}')
            continue
        found = check_page(pages[path], repo, force) + (added if path.name == 'index' + SUFFIX else [])
        for line in found:
            print(f'{name}: {line}')
        findings += len(found)
    print(f'business_check: {findings} finding(s) on {len(pages) + len(unread)} page(s)'
          + (f'; {len(unread)} page(s) cannot be read' if unread else ''))
    return 2 if unread else 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
