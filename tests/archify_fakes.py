"""Spec 040's fixtures: homes of their own, a fake node, a stub of `npx`, a fake archify and a copy of archify.

Nothing here reads or writes the real home, the real npm cache or the person's git configuration, and no real
`node` or `npx` can be found on the `PATH` of an environment built here: its `PATH` is one directory of the
fixture, holding the fakes and a shim of `git` that calls git by its full path, and on Windows, where a program
is started only as an `.exe`, git's own directory after it, which holds neither node nor npx (checked). The
installed archify is read once, to copy it into a fixture home, and never written.

    python tests/archify_fakes.py <dir> <case>

builds the fixture of one recorded run of the skill (SC-004 to SC-008) in <dir> and prints its environment, so
that a person can make that run (spec 040, tasks T009); `--list` names the cases.
"""
import json
import os
import shutil
import stat
import sys
from pathlib import Path

INSTALL = ('npx -y skills@latest add https://archify.si --skill archify --skill archify-pr --agent claude-code '
           '--global --copy --yes')
LISTING = 'npx -y skills@latest add https://archify.si --list --full-depth'
ARCHIFY_URL = 'https://github.com/tt-a1i/archify'
REAL_GIT = shutil.which('git')

# The fakes, one program: what it does is read from `<its name>.json` beside it, each call appended to
# `<its name>.calls`, one JSON list of arguments a line.
FAKE = r'''import json, os, sys
from pathlib import Path
here = Path(__file__).resolve().parent
name = sys.argv[1]
args = sys.argv[2:]
with open(here / (name + '.calls'), 'a', encoding='utf-8') as log:
    log.write(json.dumps(args) + '\n')
plan = json.loads((here / (name + '.json')).read_text(encoding='utf-8'))
if name == 'node' and args == ['--version']:
    step = plan.get('version', {})
elif name == 'node' and args and args[-1] == 'doctor':
    step = plan.get('doctor', {})
elif name == 'npx' and '--list' in args:
    step = plan.get('listing', {})
elif name == 'npx':
    step = plan.get('install', {})
    for skill, version in (step.get('writes') or {}).items():
        home = (os.environ.get('CLAUDE_CONFIG_DIR') or '').strip() or str(Path.home() / '.claude')
        target = Path(home) / 'skills' / skill
        (target / 'bin').mkdir(parents=True, exist_ok=True)
        (target / 'bin' / 'archify.mjs').write_bytes(b'')
        for file in ('package.json', 'skill-release.json'):
            text = '{}' if version is None else json.dumps({'version': version})
            (target / file).write_bytes(text.encode('utf-8'))
else:
    step = {}
if step.get('read_stdin'):
    (here / (name + '.stdin')).write_bytes(sys.stdin.buffer.read())
if step.get('sleep'):
    import time
    time.sleep(step['sleep'])
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding='utf-8')
sys.stdout.write(step.get('stdout', ''))
sys.stderr.write(step.get('stderr', ''))
sys.stdout.flush()
sys.stderr.flush()
sys.exit(step.get('exit', 0))
'''


def listing(names, ascii_bars=False, colour=False, files=False, git=False):
    """What the installer (skills 1.10.1, `dist/cli.mjs` lines 786 to 806) prints for `--list`, through clack's
    `log.message` (`@clack/prompts.mjs` lines 644 to 658), for skills of these names; with `git`, as it prints
    them from a git source (lines 1170 to 1191): a group's title with no bar, another outro."""
    bar, step, info, end = ('|', 'o', '*', '—') if ascii_bars else ('│', '◇', '●', '└')

    def paint(text):
        return f'\x1b[36m{text}\x1b[39m' if colour else text

    lines = ['┌   skills' if not ascii_bars else 'T   skills', bar, f'{step}  Found {len(names)} skills']
    for name in names:
        lines += [bar, f'{info}  Skill: {paint(name)}', bar, f'{bar}  A skill of the fixture.']
    lines += ['', bar, f'{step}  Available Skills']
    if git:
        lines += ['General']
    for name in names:
        lines += [bar, f'{bar}    {paint(name)}', bar, f'{bar}      A skill of the fixture.']
        if files:
            lines += [bar, f'{bar}      Files: 3']
    outro = 'Use --skill <name> to install specific skills' if git else 'Run without --list to install'
    lines += ['', f'{end}  {outro}', '']
    return '\n'.join(lines)


def numbered(count, prefix='line'):
    return ''.join(f'{prefix} {n}\n' for n in range(1, count + 1))


class Fixture:
    """The homes, the `PATH` and the fakes of one test, all under `base`, outside any fixture repository."""

    def __init__(self, base, xdg_state=True):
        self.base = Path(base)
        self.home = self.base / 'home'
        self.claude = self.home / '.claude'
        self.bin = self.base / 'bin'
        self.state = self.base / 'state'
        for folder in (self.claude / 'skills', self.bin, self.base / 'npm-cache', self.state):
            folder.mkdir(parents=True, exist_ok=True)
        (self.base / 'gitconfig').write_bytes(b'')
        self.xdg_state = xdg_state
        self.claude_config_dir = str(self.claude)
        self._shim('git', REAL_GIT)
        self.npx({})

    @property
    def path(self):
        if os.name != 'nt':
            return str(self.bin)
        return os.pathsep.join([str(self.bin), os.path.dirname(REAL_GIT)])

    def check_path(self):
        """No real node or npx on the PATH: only the fakes, where they are."""
        for name in ('node', 'npx'):
            found = shutil.which(name, path=self.path)
            assert found is None or Path(found).parent == self.bin, (name, found)

    @property
    def installer_dir(self):
        return self.claude / 'skills' / 'archify'

    @property
    def lock(self):
        return (self.state / 'skills' if self.xdg_state else self.home / '.agents') / '.skill-lock.json'

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if k.upper() not in ('PATH', 'HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'XDG_STATE_HOME',
                                    'NPM_CONFIG_CACHE', 'GIT_CONFIG_GLOBAL', 'APPDATA', 'LOCALAPPDATA', 'NODE_OPTIONS',
                                    # Windows then looks in the current directory first, as it does by default
                                    'NODEFAULTCURRENTDIRECTORYINEXEPATH')}
        env.update({'PATH': self.path, 'HOME': str(self.home), 'USERPROFILE': str(self.home),
                    'CLAUDE_CONFIG_DIR': self.claude_config_dir, 'npm_config_cache': str(self.base / 'npm-cache'),
                    'GIT_CONFIG_GLOBAL': str(self.base / 'gitconfig'), 'GIT_CONFIG_NOSYSTEM': '1',
                    'APPDATA': str(self.home / 'AppData' / 'Roaming'),
                    'LOCALAPPDATA': str(self.home / 'AppData' / 'Local')})
        if self.xdg_state:
            env['XDG_STATE_HOME'] = str(self.state)
        env.update(extra)
        return env

    def _shim(self, name, target):
        """`name` on the PATH, as a script with no extension and, for Windows, a `.cmd`, running `target`."""
        script = self.bin / name
        script.write_bytes(f'#!/bin/sh\nexec "{Path(target).as_posix()}" "$@"\n'.encode('utf-8'))
        script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        (self.bin / f'{name}.cmd').write_bytes(f'@"{target}" %*\r\n'.encode('utf-8'))

    def _fake(self, name, plan):
        program = self.bin / 'fake.py'
        program.write_bytes(FAKE.encode('utf-8'))
        (self.bin / f'{name}.json').write_bytes(json.dumps(plan).encode('utf-8'))
        script = self.bin / name
        script.write_bytes(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{program.as_posix()}" {name} "$@"\n'
                           .encode('utf-8'))
        script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        (self.bin / f'{name}.cmd').write_bytes(f'@"{sys.executable}" "{program}" {name} %*\r\n'.encode('utf-8'))

    def node(self, version='v22.0.0', exit=0, doctor=None):
        """A fake node: `--version` prints `version` and exits `exit`; the doctor does what `doctor` says."""
        self._fake('node', {'version': {'stdout': version + '\n' if version else '', 'exit': exit},
                            'doctor': doctor or {}})

    def real_node(self):
        """The machine's own node, by its full path, beside the fakes."""
        found = shutil.which('node')
        assert found, 'no node is installed'
        self._shim('node', found)

    def npx(self, plan):
        """The stub of `npx`: `listing` and `install` each `{stdout, stderr, exit}`, `install.writes` the fake
        archify skills it writes into the installer's directory, `{name: version or None}`."""
        self._fake('npx', plan)

    def no_npx(self):
        for name in ('npx', 'npx.cmd'):
            (self.bin / name).unlink()

    def calls(self, name):
        log = self.bin / f'{name}.calls'
        return [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()] if log.is_file() else []

    def fake_archify(self, version='3.3.5', where=None, release=None, package=None):
        """`skills/archify/` with an empty entry script and the version files: `version` in both, or the
        texts `package` and `release` as given (None leaves that file's text to `version`)."""
        folder = Path(where) if where else self.installer_dir
        (folder / 'bin').mkdir(parents=True, exist_ok=True)
        (folder / 'bin' / 'archify.mjs').write_bytes(b'')
        default = '{}' if version is None else json.dumps({'version': version})
        (folder / 'package.json').write_bytes((default if package is None else package).encode('utf-8'))
        (folder / 'skill-release.json').write_bytes((default if release is None else release).encode('utf-8'))
        return folder

    def copy_archify(self, source, version):
        """A copy of the installed archify in the installer's directory, its version files set to `version`."""
        shutil.copytree(source, self.installer_dir, ignore=shutil.ignore_patterns('node_modules/.cache'))
        for name in ('package.json', 'skill-release.json'):
            path = self.installer_dir / name
            data = json.loads(path.read_text(encoding='utf-8'))
            data['version'] = version
            path.write_bytes(json.dumps(data, indent=2).encode('utf-8'))
        return self.installer_dir

    def write_lock(self, text):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        self.lock.write_bytes(text.encode('utf-8'))


def installed_archify(project=Path(__file__).resolve().parent.parent):
    """The archify installed on this machine where Claude Code finds it, as the preflight looks: the project's
    (by default the kit's own), the user's, then the installed plugins'; or None. Read, never written."""
    home = Path((os.environ.get('CLAUDE_CONFIG_DIR') or '').strip() or Path.home() / '.claude')
    places = [Path(project) / '.claude' / 'skills' / 'archify', home / 'skills' / 'archify']
    places += sorted((home / 'plugins').glob('cache/*/*/*/skills/archify'))
    found = next((d for d in places if (d / 'bin' / 'archify.mjs').is_file()), None)
    return found if found and shutil.which('node') else None


_SESSION = {}


def business_env():
    """The environment of the business tests of 036 and 039 that run the preflight or the refresh: the machine's
    own PATH and node, but homes, an npm cache and a state directory of the run's own, holding a copy of the
    installed archify wherever the preflight would find one, and a git global configuration holding only the kit's source, so
    that no such run reads the real home. Made once per test session."""
    if 'env' not in _SESSION:
        import atexit
        import tempfile
        base = Path(tempfile.mkdtemp(prefix='kit-business-home-'))
        atexit.register(shutil.rmtree, base, True)
        home = base / 'home'
        (home / '.claude' / 'skills').mkdir(parents=True)
        (base / 'npm-cache').mkdir()
        (base / 'state').mkdir()
        source = installed_archify()
        if source:
            shutil.copytree(source, home / '.claude' / 'skills' / 'archify')
        gateway = subprocess_output(['git', 'config', '--global', '--get', 'kit.gateSource'])
        config = base / 'gitconfig'
        config.write_bytes((f'[kit]\n\tgateSource = {gateway}\n' if gateway else '').encode('utf-8'))
        env = {k: v for k, v in os.environ.items() if k.upper() not in ('HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR',
                                                                       'XDG_STATE_HOME', 'NPM_CONFIG_CACHE')}
        env.update({'HOME': str(home), 'USERPROFILE': str(home), 'CLAUDE_CONFIG_DIR': str(home / '.claude'),
                    'XDG_STATE_HOME': str(base / 'state'), 'npm_config_cache': str(base / 'npm-cache'),
                    'GIT_CONFIG_GLOBAL': str(config), 'GIT_CONFIG_NOSYSTEM': '1'})
        _SESSION['env'] = env
    return dict(_SESSION['env'])


def subprocess_output(argv):
    import subprocess
    done = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8')
    return done.stdout.strip() if done.returncode == 0 else ''


# The recorded runs a person makes (T009): each case, the fakes it sets.
CASES = {
    'old-no': 'real node, a copy of archify at 3.3.3; answer no',
    'unknown': 'real node, a copy of archify whose version is "abc"; no question',
    'missing-no': 'fake node v22.0.0, no archify; answer no',
    'missing-yes': 'fake node v22.0.0, no archify, the listing names archify and archify-pr; answer yes',
    'old-node': 'fake node v16.20.0, no archify; no question',
    'third-skill': 'fake node v22.0.0, no archify, the listing names a third skill; answer yes',
    'unparsed': 'fake node v22.0.0, no archify, a listing that cannot be read; answer yes',
    'unmanaged': 'fake node v22.0.0, an archify directory holding one file, a lock naming another skill; answer yes',
    'listing-fails': 'fake node v22.0.0, no archify, the listing exits 3 after 15 lines; answer yes',
    'project-copy': 'fake node v22.0.0, the install writes 3.3.5, a 3.3.3 committed in .claude/skills; answer yes',
    'close': 'fake node v22.0.0, no archify, fixture E; ask for the close of 008-n; nothing is asked',
}


def build_case(base, case, repo_builder=None):
    fx = Fixture(base)
    two = listing(['archify', 'archify-pr'])
    if case in ('old-no', 'unknown'):
        fx.real_node()
        source = installed_archify()
        assert source, 'this run needs an installed archify'
        fx.copy_archify(source, '3.3.3' if case == 'old-no' else 'abc')
    elif case == 'old-node':
        fx.node('v16.20.0')
    else:
        fx.node('v22.0.0')
    plans = {'missing-yes': {'listing': {'stdout': two}},
             'third-skill': {'listing': {'stdout': listing(['archify', 'archify-pr', 'other'])}},
             'unparsed': {'listing': {'stdout': 'no listing here\n'}},
             'unmanaged': {'listing': {'stdout': two}},
             'listing-fails': {'listing': {'stderr': numbered(15), 'exit': 3}},
             'project-copy': {'listing': {'stdout': two}, 'install': {'writes': {'archify': '3.3.5'}}}}
    fx.npx(plans.get(case, {}))
    if case == 'unmanaged':
        (fx.installer_dir).mkdir(parents=True)
        (fx.installer_dir / 'notes.txt').write_bytes(b'kept by hand\n')
        fx.write_lock(json.dumps({'version': 3, 'skills': {'other': {}}}))
    repo = fx.base / ('E' if case == 'close' else 'B')
    if repo_builder:
        repo_builder(repo)
        if case == 'project-copy':
            fx.fake_archify('3.3.3', where=repo / '.claude' / 'skills' / 'archify')
    return fx, repo


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '--list':
        for name, what in CASES.items():
            print(f'{name}: {what}')
        sys.exit(0)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import business_fixture as bf
    out, case = Path(sys.argv[1]), sys.argv[2]

    fx, repo = build_case(out, case, bf.build_closing if case == 'close' else bf.build_b)
    if case == 'project-copy':
        bf.commit(repo, 'a hand-copied archify of the project', '2026-12-11T09:00:00+00:00')
    def posix(path):
        text = Path(path).as_posix()
        return f'/{text[0].lower()}{text[2:]}' if os.name == 'nt' and text[1:2] == ':' else text

    # The person's own PATH, every directory that holds a node or an npx left out, after the fakes.
    kept = [d for d in os.environ.get('PATH', '').split(os.pathsep)
            if d and not (shutil.which('node', path=d) or shutil.which('npx', path=d))]
    print(f'# spec 040, case {case}: {CASES[case]}')
    print(f'# the fixture repository: {repo}')
    print('# In a POSIX shell (Git Bash on Windows), run these, then start Claude Code in the fixture repository with')
    print("# this branch's plugin, `claude --plugin-dir <worktree>/plugins/francis-kit`, log in once in this home,")
    print('# ask for the business document (or, in the case close, the close), answer as the case says, and keep the output.')
    print('export PATH="' + ':'.join(posix(d) for d in [fx.bin] + kept) + '"')
    for key in ('HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'XDG_STATE_HOME', 'npm_config_cache', 'GIT_CONFIG_GLOBAL'):
        value = fx.env().get(key)
        if value is not None:
            print(f'export {key}="{posix(value)}"')
    print('export GIT_CONFIG_NOSYSTEM=1')
