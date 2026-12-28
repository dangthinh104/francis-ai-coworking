"""What each `test` entry of a project reads, by the keys `reads` and `read_by_none` of .claude/kit.yml (058).

Shared by the doctor (S01) and the report (change_report.py). A path is a file or a directory from the top of the
repository. A file no item names counts for every entry, so a key that is not whole makes more run, never less.
"""
import posixpath
import re

MANIFEST = '.claude/kit.yml'
OWN, NOBODY, OTHER = 'own', 'nobody', 'other'       # who reads a file, for one entry


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and '\0' not in value


def entries_of(project):
    """The `test` entries of a project, each once, as the manifest has them."""
    test = project.get('test')
    return list(dict.fromkeys(t for t in test if _text(t))) if isinstance(test, list) else []


def clean(path):
    """The path without `./` and a last `/`; `.` is the top of the repository."""
    return posixpath.normpath(path.strip())


def leads_out(path):
    return path.startswith('/') or '\\' in path or path.split('/')[0] == '..' or bool(re.match(r'[A-Za-z]:', path))


def lies_under(name, path):
    return name == path or name.startswith(path + '/')


def _path_problems(label, paths, tracked):
    """(what is wrong with a list of paths, the good ones)."""
    found, good = [], []
    for path in paths:
        if not _text(path):
            found.append(f'{label}: {path!r} is not a path')
        elif leads_out(clean(path)):
            found.append(f'{label}: {path!r} must be a path from the top of the repository, with `/`')
        elif clean(path) == '.':
            found.append(f'{label}: {path!r} is the whole repository: an entry that reads all of it has no item')
        elif tracked is not None and clean(path) not in tracked:
            found.append(f'{label}: git tracks nothing at {path!r}')
        else:
            good.append(clean(path))
    return found, good


def with_folders(names):
    """The files and every directory above one."""
    found = set(names)
    for name in list(found):
        while '/' in name:
            name = name.rsplit('/', 1)[0]
            if name in found:
                break
            found.add(name)
    return found


def problems(project, tracked):
    """What S01 says of the two keys (058/FR-002). `tracked`: the files git tracks and their directories, or None
    where git cannot say."""
    found, named, read = [], set(), set()
    items = project.get('reads', [])
    if not isinstance(items, list):
        return ['reads must be a list of items with `test` and `paths`']
    for i, item in enumerate(items, 1):
        label = f'reads, item {i}'
        if not isinstance(item, dict) or set(item) != {'test', 'paths'} or not _text(item['test']):
            found.append(f'{label}: must hold `test`, an entry of the project word for word, and `paths`, and nothing else')
            continue
        entry = item['test'].strip()
        if entry not in {e.strip() for e in entries_of(project)}:
            found.append(f'{label}: the project has no `test` entry {entry!r}')
        elif entry in named:
            found.append(f'{label}: an earlier item names {entry!r}')
        named.add(entry)
        if not isinstance(item['paths'], list) or not item['paths']:
            found.append(f'{label}: `paths` must be a list with at least one path')
            continue
        wrong, good = _path_problems(label, item['paths'], tracked)
        found += wrong
        read.update(good)
    nobody = project.get('read_by_none', [])
    if not isinstance(nobody, list):
        return found + ['read_by_none must be a list of paths']
    wrong, good = _path_problems('read_by_none', nobody, tracked)
    return found + wrong + [f'{path!r} stands in both reads and read_by_none' for path in sorted(read & set(good))]


def has_keys(project):
    return 'reads' in project or 'read_by_none' in project


def readers(projects):
    """{(index of the project, entry): a function that gives OWN, NOBODY or OTHER for a file} of a whole manifest."""
    items = {(i, item['test'].strip()): [clean(p) for p in item['paths']]
             for i, project in enumerate(projects) for item in project.get('reads', [])}

    def reader(key, nobody):
        own = items.get(key)
        others = [path for other, paths in items.items() if other != key for path in paths]
        ranked = sorted([(len(p), OWN, p) for p in own or []] + [(len(p), NOBODY, p) for p in nobody], reverse=True)

        def who(name):
            if name == MANIFEST:
                return OWN
            nearest = next((kind for _, kind, path in ranked if lies_under(name, path)), None)
            if nearest:
                return nearest
            return OTHER if own is not None and any(lies_under(name, path) for path in others) else OWN
        return who

    return {(i, entry): reader((i, entry.strip()), [clean(p) for p in project.get('read_by_none', [])])
            for i, project in enumerate(projects) for entry in entries_of(project)}
