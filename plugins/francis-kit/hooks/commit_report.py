"""After a Bash call, tell the session and the person what it committed that approves a spec or changes an
approved requirement with no prompt before it (spec 034).

Claude Code runs this after each Bash call, with the call as JSON on standard input. It reads the record the
commit guard wrote before the call, judges the commits made on top of each recorded HEAD, and prints one message
or nothing. It always exits 0: it never allows, never blocks, and cannot undo a commit.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # also under PYTHONSAFEPATH
from commit_guard import (DEBUG, SPEC_DIRS, blobs, first_line, git, id_order, judge, load_kit_spec, project_roots,
                          record_directory, record_name, versions)  # noqa: E402

SESSION = ('francis-kit: this Bash call committed what is listed at the end: approvals of specs, changed requirements '
           'of approved specs, or commits that were not checked. No prompt before this call named these items, except '
           'an item "first committed as" a Status, which the gate names whatever that prompt\'s answer was. Only a '
           'person approves a spec or a change to an approved requirement, by answering yes to one question: for a '
           'spec, the question that names it, its number of requirements and that no open question is left; for a '
           'changed requirement, the question that quotes its old and its new text. A go-ahead given before that '
           'question, or a commit by a subagent, is not an approval, and a dated line under the spec\'s Decisions that '
           'names an item records an approval only if the person gave that yes. For an item that "becomes" a Status or '
           '"changes", S20 (the spec history) is cleared by that dated line, added after the person\'s yes. An item '
           '"first committed as" a Status is cleared only on a new branch on which the spec\'s Draft is committed '
           'first. An item "more than 50 commits, not checked" was not read. Whether the commit is undone is the '
           'person\'s decision. A push sends these commits to the gate, where S20 names each item not cleared; commits '
           'pushed to the branch that pull requests target are named by no gate. Committed: {items}')
PERSON = ('francis-kit: a Bash call committed what is listed at the end: approvals of specs, changed requirements of '
          'approved specs, or commits that were not checked. No prompt before it named these items, except an item '
          '"first committed as" a Status, which the gate names whatever you answered. If you did not answer yes to the '
          'approval question for each item, it needs your decision before it is merged; commits pushed to the branch '
          'that pull requests target are named by no gate. Committed: {items}')
UNABLE_SESSION = ('francis-kit could not check what this Bash call committed ({error}): whether it approves a spec or '
                  'changes an approved requirement without the person\'s yes is not known, and only a person approves '
                  'either.')
UNABLE_PERSON = ('francis-kit could not check what a Bash call committed ({error}): check that it approves no spec and '
                 'changes no approved requirement without your yes.')
EVENTS = ('PostToolUse', 'PostToolUseFailure')
CAP = 50
OVER = 'more than 50 commits, not checked'
LIMIT = 10000                       # Claude Code's cap on additionalContext and systemMessage
FULL_ID = re.compile(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}')


def output(event, to_session, to_person):
    print(json.dumps({'systemMessage': to_person,
                      'hookSpecificOutput': {'hookEventName': event, 'additionalContext': to_session}}))


def valid(record):
    """The entries of a valid record (034, Terms); ValueError for anything else."""
    entries = record.get('repositories') if isinstance(record, dict) else None
    if not isinstance(entries, list):
        raise ValueError('the record holds no list of repositories')
    for entry in entries:
        if not (isinstance(entry, dict) and isinstance(entry.get('path'), str) and 'head' in entry
                and (entry['head'] is None or isinstance(entry['head'], str) and FULL_ID.fullmatch(entry['head']))
                and isinstance(entry.get('asked'), list) and all(isinstance(a, str) for a in entry['asked'])
                and isinstance(entry.get('unchecked'), bool) and not (entry['unchecked'] and entry['asked'])):
            raise ValueError(f'the record holds an entry that is not valid: {json.dumps(entry)[:200]}')
    return entries


def checked(done, what):
    if done.returncode != 0:
        raise RuntimeError(f'git {what} failed: {first_line(done.stderr)}')
    return done.stdout.decode('utf-8', errors='replace')


def is_ancestor(top, older, newer):
    done = git(top, 'merge-base', '--is-ancestor', older, newer)
    if done.returncode not in (0, 1):               # 1 is "no"; anything else, such as an unknown commit, fails
        raise RuntimeError(f'git merge-base failed: {first_line(done.stderr)}')
    return done.returncode == 0


def on_first_parent_line(top, older, newer):
    """Whether `git rev-list --first-parent newer` lists `older` (034, Terms, "The base")."""
    if not is_ancestor(top, older, newer):
        return False
    full = checked(git(top, 'rev-parse', '--verify', '-q', f'{older}^{{commit}}'), 'rev-parse').strip()
    walked = checked(git(top, 'rev-list', '--first-parent', '--parents', newer, f'^{full}', '--'), 'rev-list')
    lines = [line.split() for line in walked.splitlines() if line]
    return not lines or (len(lines[-1]) > 1 and lines[-1][1] == full)


def recorded(path):
    """Whether `path` is still a directory where git names that same path as the top (034, Terms)."""
    if not os.path.isdir(path):
        return False
    done = git(path, 'rev-parse', '--show-toplevel')
    return done.returncode == 0 and done.stdout.decode('utf-8', errors='replace').rstrip('\n') == path


def commits_of_the_call(top, head):
    """(the base, None for none; the commits of the call, newest first, as (id, first parent or None)), at most
    CAP + 1 of them (034, Terms: the base, the commits of a call)."""
    now = git(top, 'rev-parse', '--verify', '-q', 'HEAD^{commit}')
    if now.returncode != 0:
        return None, []
    newest = now.stdout.decode('utf-8', errors='replace').strip()
    base = head
    if head is not None and not on_first_parent_line(top, head, newest):
        if is_ancestor(top, head, newest):          # off the first-parent line, as after a --no-ff merge: no base
            return None, []
        parent = git(top, 'rev-parse', '--verify', '-q', f'{head}^1')
        if parent.returncode != 0:                  # a root commit was replaced: no base
            return None, []
        base = parent.stdout.decode('utf-8', errors='replace').strip()
        if not on_first_parent_line(top, base, newest):
            return None, []
    listed = checked(git(top, 'rev-list', '--first-parent', '--no-merges', '--parents', f'--max-count={CAP + 1}',
                         newest, *([f'^{base}'] if base else []), '--'), 'rev-list')
    commits = [line.split() for line in listed.splitlines() if line]
    return base, [(ids[0], ids[1] if len(ids) > 1 else None) for ids in commits]


def changed_specs(kit_spec, top, commits):
    """{commit: the spec files it adds or changes}: a file the commit leaves alone or deletes holds no item."""
    pathspecs = [f':(glob){root}{d}/*/spec.md' for root in project_roots(kit_spec, top) for d in SPEC_DIRS]
    done = git(top, 'diff-tree', '--stdin', '-r', '-z', '--root', '--name-only', '--diff-filter=d', '--', *pathspecs,
               data=''.join(f'{c}\n' for c, _ in commits).encode('utf-8'))
    found, commit = {}, None
    for token in checked(done, 'diff-tree').split('\0'):
        if '/' not in token and token:              # a commit's id; every path matched holds a `/`
            commit = found.setdefault(token, [])
        elif token and kit_spec.FEATURE_DIR.match(token.split('/')[-2]):
            commit.append(token)
    return found


def items(kit_spec, top, commits, asked):
    """The items of a repository (034, Terms), what the prompt before the call asked about left out."""
    changed = changed_specs(kit_spec, top, commits)
    pairs = [(c, parent, path) for c, parent in commits for path in changed.get(c, [])]
    queries = [q for c, parent, path in pairs for q in [f'{c}:{path}'] + ([f'{parent}:{path}'] if parent else [])]
    texts = iter(versions(top, queries, blobs(kit_spec, top, queries)) if queries else [])
    moves, ids = {}, {}
    for _, parent, path in pairs:                   # newest first: a feature's move is the newest commit's
        text, before = next(texts), next(texts) if parent else None
        feature = path.split('/')[-2]
        moved, changed_ids = judge(kit_spec, text, before)
        if moved and feature not in moves:
            moves[feature] = (f'{feature} first committed as {moved}' if before is None
                              else f'{feature} becomes {moved}')
        ids.setdefault(feature, set()).update(changed_ids)
    named = []
    for feature in sorted(ids):
        move = moves.get(feature)
        if move and (feature not in asked or ' first committed as ' in move):
            named.append(move)
        named += [f'{feature}/{rid} changes' for rid in sorted(ids[feature], key=id_order)
                  if f'{feature}/{rid}' not in asked]
    return named


def judged(entries):
    """[(path, base, items)] for each recorded repository with an item, in the order of their paths."""
    kit_spec, groups = None, []
    for entry in sorted(entries, key=lambda e: e['path']):
        if entry['unchecked'] or not recorded(entry['path']):
            continue
        base, commits = commits_of_the_call(entry['path'], entry['head'])
        if len(commits) > CAP:
            named = [OVER]
        elif commits:
            kit_spec = kit_spec or load_kit_spec()
            named = items(kit_spec, entry['path'], commits, set(entry['asked']))
        else:
            named = []
        if named:
            groups.append((entry['path'], base, named))
    return groups


def listed(groups):
    """`<items>`: every item, or the first ones that fit in the text to the session and how many are left out."""
    text, ends, last = '', [0], None
    for top, base, named in groups:
        for item in named:
            text += (', ' if top == last else ('; ' if text else '') + f'{top}, since {base or "its first commit"}: ')
            text += item
            ends.append(len(text))
            last = top
    room = LIMIT - len(SESSION.format(items=''))
    if len(text) <= room:
        return text
    for kept in range(len(ends) - 2, -1, -1):
        cut = f'{text[:ends[kept]]}, and {len(ends) - 1 - kept} more'
        if len(cut) <= room:
            return cut
    return cut


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode('utf-8', errors='replace'))
    except Exception:
        return
    event = data.get('hook_event_name') if isinstance(data, dict) else None
    if event not in EVENTS or data.get('tool_name') != 'Bash':
        return
    name = record_name(data)
    directory = record_directory() if name else None
    if directory is None or not os.path.lexists(os.path.join(directory, name)):
        return                              # 034/FR-008: no git process, no kit_spec
    path = os.path.join(directory, name)
    try:
        try:
            with open(path, 'rb') as fh:
                raw = fh.read()
        finally:
            os.unlink(path)                 # 034/FR-007
        groups = judged(valid(json.loads(raw.decode('utf-8'))))
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
        output(event, UNABLE_SESSION.format(error=error), UNABLE_PERSON.format(error=error))
        return
    if groups:
        items_text = listed(groups)
        output(event, SESSION.format(items=items_text), PERSON.format(items=items_text))


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        if DEBUG:
            raise
    sys.exit(0)
