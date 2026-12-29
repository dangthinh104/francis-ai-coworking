"""What a project adds to the files spec_refs.py reads, by the key `scan` of .claude/kit.yml (062).

Shared by the doctor (S01) and spec_refs.py. A pattern is matched by git as `:(glob)` from the project's root.
"""
import kit_schema

LISTS = ('code_also', 'tests_also')


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and '\0' not in value


def problems(scan):
    """What S01 says of the key (062/FR-008)."""
    if not isinstance(scan, dict):
        return [f'scan must hold {" or ".join(LISTS)}, each a list of patterns']
    found = [f'scan: unknown keys: {", ".join(sorted(map(str, set(scan) - set(LISTS))))}'] if set(scan) - set(LISTS) else []
    for name in (n for n in LISTS if n in scan):
        if not isinstance(scan[name], list):
            found.append(f'scan: {name} must be a list of patterns')
            continue
        found += [f'scan: {name}: {p!r} must be a pattern from the root of the project, not empty, with no `/` at its start and no `..`'
                  for p in scan[name] if not _text(p) or p.startswith('/') or '..' in p]
    return found


def of(top, root):
    """({list: its patterns} of the project at `root`, None), or (None, why the key cannot be used) (062/FR-007).
    `top` is the git root. Without a manifest, or without such a project, there is nothing to add."""
    if not (top / '.claude' / 'kit.yml').is_file():
        return {}, None
    import kit_doctor       # the doctor imports this module
    data, problem, _ = kit_doctor.load_manifest(top)
    if problem:
        return None, problem
    for project in kit_schema.projects_of(data):
        if 'scan' in project and _text(project.get('root')) and (top / project['root']).resolve() == root:
            wrong = problems(project['scan'])
            return (None, f'.claude/kit.yml: {"; ".join(wrong)}') if wrong else (project['scan'], None)
    return {}, None
