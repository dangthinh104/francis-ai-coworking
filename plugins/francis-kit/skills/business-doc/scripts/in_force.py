#!/usr/bin/env python3
"""The requirements in force of a project, by capability: what its business document may say.

Usage: in_force.py [--root DIR]

A requirement is in force when a living spec declares it and does not mark it removed, or a
Released feature declares it, and no Released feature lists it under `## Removed`. A living spec
declares `NNN/FR-001` on a line that opens with a marker, as `kit_spec` reads a feature's ids;
the line `close-feature` writes in place of a removed one opens with `Removed by` after the id.

Prints one line per requirement, `<capability>  <id>  <file>`, sorted. Exit 0; 1 when there is
nothing to document (no living spec and no Released feature); 2 on an error it did not foresee.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kit-init' / 'scripts'))
import kit_spec  # noqa: E402

LIVING = re.compile(rf'{kit_spec.MARKER}(\d{{3}}/{kit_spec.ID})(.*)$', re.M)
LISTED = re.compile(rf'(?<![\w/-])(?:(\d{{3}})/)?({kit_spec.ID})')


def living_declarations(text):
    """[(id, marked removed)] of a living spec, in the order they are written."""
    found = []
    for rid, rest in LIVING.findall(kit_spec.body(text)):
        found.append((rid, rest.lstrip('*: \t').startswith('Removed by')))
    return found


def living_ids(text):
    """The ids a living spec declares and does not mark removed (036/FR-010)."""
    return {rid for rid, gone in living_declarations(text) if not gone}


def living_specs(root):
    """{capability: path} of `specs/_living/<capability>/spec.md`."""
    base = root / 'specs' / '_living'
    return {p.parent.name: p for p in sorted(base.glob('*/spec.md'))} if base.is_dir() else {}


def released(root):
    """[(number, path, text)] of the features whose Status is Released."""
    found = []
    for path in sorted((root / 'specs').glob('*/spec.md')):
        match = kit_spec.FEATURE_DIR.match(path.parent.name)
        text = kit_spec.read(path)
        if match and text is not None and kit_spec.status(text) == 'Released':
            found.append((match.group(1), path, text))
    return found


def removed(features):
    """Every `NNN/ID` the Released features list under `## Removed`; a bare id is the feature's own."""
    gone = set()
    for number, _, text in features:
        for section in kit_spec.REMOVED.findall(kit_spec.body(text)):
            gone |= {f'{own or number}/{rid}' for own, rid in LISTED.findall(section)}
    return gone


def in_force(root):
    """{id: (capability, path)} of the requirements in force under `root`."""
    features = released(root)
    found = {}
    for capability, path in living_specs(root).items():
        for rid in living_ids(kit_spec.read(path) or ''):
            found[rid] = (capability, path)
    for number, path, text in features:
        capability = next(iter(kit_spec.fields('Capability', text)), '')
        for rid in kit_spec.requirements(text):
            found.setdefault(f'{number}/{rid}', (capability, path))
    gone = removed(features)
    return {rid: where for rid, where in found.items() if rid not in gone}


def nothing_to_document(root):
    return not living_specs(root) and not released(root)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except Exception as exc:  # a crash is never a verdict
        print(f'in_force.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', type=Path, default=Path('.'), help='project root (default: .)')
    root = ap.parse_args(argv).root.resolve()
    if nothing_to_document(root):
        print('nothing to document: no living spec and no Released feature')
        return 1
    rows = sorted((capability, rid, path.relative_to(root).as_posix())
                  for rid, (capability, path) in in_force(root).items())
    for capability, rid, path in rows:
        print(f'{capability}  {rid}  {path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
