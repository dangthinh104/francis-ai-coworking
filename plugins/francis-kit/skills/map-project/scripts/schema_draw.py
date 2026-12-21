#!/usr/bin/env python3
"""Draw a project's schema with its rating: one archify candidate for each picture of a plan (spec 046).

Usage: schema_draw.py [--repo DIR] [--project NAME] [--check]

Reads docs/diagrams/schema.json, the entry `rating` of .claude/kit.yml and the plan docs/diagrams/erd/pictures.yml
as they stand on disk, and writes docs/diagrams/erd/<name>.json for each picture. It needs no Docker, no database
and no archify, which renders the files. The plan: references/schema-pictures.md of the plugin.

--check writes nothing and says which files are not what a run would write.

Exit 0 when the files were written, or with --check are right; 1 when --check found one that is not; 2 when there
is nothing to draw from, or the plan is not whole.
"""
import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schema_rating  # noqa: E402
from schema_rating import RULES, CannotRate, Pattern, kit_schema  # noqa: E402

FOLDER = 'docs/diagrams/erd'
PLAN = f'{FOLDER}/pictures.yml'
MOST = 13           # rows and columns of archify's grid
NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,59}')
DOTS = ('cyan', 'amber', 'violet')
MANY_LINES = 20     # past it, lines shared their way in the pilots and could not be told apart
WORDS = {
    'en': {
        'axes': ('Query speed', 'Consistency', 'Good practice'), 'not rated': 'not rated', 'about': 'About this picture',
        'weights': {'defect': 'defect', 'risk': 'risk', 'review': 'to review', 'candidate': 'to review'},
        'built': 'Built from the migrations at commit {}, on {}. The database in production may differ.',
        'marks': 'Beside a table: the ids of the problems found there, and how many. One problem may concern several columns.',
        'uncounted': 'C5 is not counted beside the table.', 'guess': 'C5? is a guess that a person has yet to confirm.',
        'arrow': '→ names the table a column points to, by a foreign key or a link. Lines may run together: where in doubt, trust the arrow.',
        'out': 'FK → is a foreign key to a table that is not in this picture. A foreign key to the table itself has the FK badge and → with its own name, and no line.',
        'dashed': 'A dashed line is a link that is meant and that no foreign key declares.',
        'without': 'Rules with no case on {}: {}.', 'accepted': 'Accepted by a person, and not marked: {}.',
        'framework': 'Not marked, since Laravel writes them by itself: C3 on {}; B3 on a bigint id.', 'legend': None},
    'vi': {
        'axes': ('Tốc độ truy vấn', 'Tính nhất quán', 'Cách làm tốt'), 'not rated': 'không chấm', 'about': 'Về hình này',
        'weights': {'defect': 'lỗi', 'risk': 'rủi ro', 'review': 'nên xem lại', 'candidate': 'nên xem lại'},
        'built': 'Dựng từ migration ở commit {}, trên {}. Database production có thể khác.',
        'marks': 'Cạnh tên bảng: mã các vấn đề tìm thấy và số lượng. Một vấn đề có thể liên quan đến nhiều cột.',
        'uncounted': 'C5 không tính vào số cạnh tên bảng.', 'guess': 'C5? là phỏng đoán chưa có người xác nhận.',
        'out': 'FK → là khoá ngoại tới bảng không có trong hình này. Khoá ngoại tới chính bảng đó có nhãn FK và → với tên của chính nó, không có đường nối.',
        'arrow': 'Dấu → cho biết cột trỏ tới bảng nào. Các đường nối có thể chạy chung một đoạn: khi khó nhìn, hãy đọc theo dấu →.',
        'dashed': 'Nét đứt là quan hệ có chủ ý mà không có khoá ngoại.',
        'without': 'Quy tắc không áp dụng cho {}: {}.', 'accepted': 'Đã có người chấp nhận, không đánh dấu: {}.',
        'framework': 'Không đánh dấu C3 ở {} và B3 ở id kiểu bigint, vì Laravel tự tạo các cột này.',
        'legend': {'pk': 'Khoá chính', 'fk': 'Khoá ngoại', 'uk': 'Khoá duy nhất', 'one': 'Một', 'many': 'Nhiều',
                   'optional': 'Có thể không có'}},
}
# What each rule finds, and what may come of it.
MEANS = {
    'en': {
        'Q1': ('a foreign key that no index covers', 'Finding the children, or deleting a parent, reads the whole table.'),
        'Q2': ('an index that another one begins with', 'It slows each write and helps no search further.'),
        'C1': ('a foreign key of another type than the column it points to', 'A value may not fit.'),
        'C2': ('a unique key with a column that may be NULL', 'It lets duplicates in when that column is NULL.'),
        'C3': ('a time with no time zone', 'Which moment it was depends on who reads it.'),
        'C4': ('a unique key that counts deleted rows', 'A deleted row blocks a new one with the same value.'),
        'C5': ('a column that points, or seems to point, to another table with no foreign key', 'It can point to a row that is gone.'),
        'C6': ('a table with no primary key', 'A row cannot be told from its copy.'),
        'C7': ('a storage engine that keeps no foreign key', 'Links are not guarded.'),
        'B1': ('a pair of type and id that can point to any table', 'No foreign key can guard it.'),
        'B2': ('columns of one kind, numbered', 'One more needs a migration.'),
        'B3': ('serial in place of an identity column', 'PostgreSQL advises identity for new tables.'),
        'B4': ('money in a type that rounds', 'Sums drift.'),
        'B5': ('text in utf8mb3', 'It holds no emoji, nor any character of four bytes.')},
    'vi': {
        'Q1': ('khoá ngoại chưa có index', 'Tìm dòng con, hoặc xoá dòng cha, phải đọc cả bảng.'),
        'Q2': ('index thừa, vì một index khác đã bắt đầu bằng đúng các cột này', 'Mỗi lần ghi chậm thêm mà không tìm nhanh hơn.'),
        'C1': ('khoá ngoại khác kiểu với cột nó trỏ tới', 'Có thể có giá trị không lưu vừa.'),
        'C2': ('khoá duy nhất có cột được để trống', 'Dòng trùng vẫn lọt vào khi cột đó là NULL.'),
        'C3': ('thời gian không có múi giờ', 'Cùng một giá trị, mỗi nơi có thể hiểu thành một thời điểm khác nhau.'),
        'C4': ('khoá duy nhất tính cả dòng đã xoá mềm', 'Dòng đã xoá vẫn chặn dòng mới trùng giá trị.'),
        'C5': ('cột trỏ, hoặc có vẻ trỏ, sang bảng khác mà không có khoá ngoại', 'Có thể trỏ tới dòng không còn tồn tại.'),
        'C6': ('bảng không có khoá chính', 'Không phân biệt được một dòng với bản sao của nó.'),
        'C7': ('storage engine không hỗ trợ khoá ngoại', 'Quan hệ giữa các bảng không được bảo vệ.'),
        'B1': ('cặp type và id có thể trỏ tới bất kỳ bảng nào', 'Không đặt được khoá ngoại để bảo vệ.'),
        'B2': ('các cột cùng loại, tên có đánh số', 'Thêm một giá trị nữa là phải thêm migration.'),
        'B3': ('id dùng kiểu serial cũ, chưa dùng identity', 'PostgreSQL khuyên dùng identity cho bảng mới.'),
        'B4': ('tiền lưu ở kiểu bị làm tròn', 'Cộng dồn sẽ lệch.'),
        'B5': ('văn bản lưu bằng bảng mã utf8mb3', 'Không chứa được emoji và các ký tự bốn byte.')},
}


# The plan -----------------------------------------------------------------------------------------------------------

def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def unknown(data, parts, label):
    extra = sorted(str(k) for k in data if k not in parts)
    return [f'{label}: unknown parts: {", ".join(extra)}'] if extra else []


def picture_problems(picture, label):
    if not isinstance(picture, dict):
        return [f'{label} must be a mapping with name, title and groups']
    found = unknown(picture, ('name', 'title', 'groups'), label)
    if not (isinstance(picture.get('name'), str) and NAME.fullmatch(picture['name'])):
        found.append(f'{label}: name must be small letters, digits and hyphens, 60 at most')
    if not is_text(picture.get('title')):
        found.append(f'{label}: title must be a text')
    groups = picture.get('groups')
    if not (isinstance(groups, dict) and groups and all(map(is_text, groups)) and all(
            isinstance(g, list) and g and all(map(is_text, g)) for g in groups.values())):
        return [*found, f'{label}: groups must map each label to a list of tables']
    names = [t for g in groups.values() for t in g]
    if any('*' in t for t in names):
        found.append(f'{label}: a table in groups is named whole, with no *')
    if len(groups) > MOST or any(len(g) > MOST for g in groups.values()):
        found.append(f'{label}: more than {MOST} groups, or {MOST} tables in a group: make two pictures of it')
    return found


def plan_problems(plan):
    """What is wrong with the plan by itself, without the schema."""
    if not isinstance(plan, dict):
        return ['it must be a mapping with pictures']
    found = unknown(plan, ('language', 'pictures', 'links', 'not_drawn'), 'the plan')
    if not (isinstance(plan.get('language', 'en'), str) and plan.get('language', 'en') in WORDS):
        found.append(f'language must be one of {", ".join(WORDS)}')
    pictures = plan.get('pictures')
    if not (isinstance(pictures, list) and pictures):
        found.append('pictures must be a list of at least one')
        pictures = []
    for number, picture in enumerate(pictures, 1):
        found += picture_problems(picture, f'pictures[{number}]')
    names = Counter(p['name'] for p in pictures if isinstance(p, dict) and isinstance(p.get('name'), str))
    found += [f'two pictures are named {n}' for n, times in names.items() if times > 1]
    if 'not_drawn' in plan and not (isinstance(plan['not_drawn'], list) and all(map(is_text, plan['not_drawn']))):
        found.append('not_drawn must be a list of tables')
    links = plan.get('links', [])
    if not isinstance(links, list):
        return [*found, 'links must be a list']
    for number, link in enumerate(links, 1):
        label = f'links[{number}]'
        if not isinstance(link, dict):
            found.append(f'{label} must be a mapping with from and to')
            continue
        found += unknown(link, ('from', 'to'), label)
        found += [f'{label}: {end} must be a table.column, with no *' for end in ('from', 'to')
                  if not is_text(link.get(end)) or '.' not in link[end] or '*' in link[end]]
    return found


class Plan:
    """The plan, with each name in it found in the schema. `missing` holds those that were not."""

    def __init__(self, data, engine, schemas, tables):
        def find(text):
            return next((n for n in tables if Pattern(text, engine, schemas).is_table(n)), None)

        def find_column(text):
            pattern = Pattern(text, engine, schemas)
            return next(((n, c) for n, t in tables.items() for c in t.columns if pattern.is_column(n, c)), None)
        problems, self.missing = [], []
        self.words, self.language = WORDS[data.get('language', 'en')], data.get('language', 'en')
        out = [Pattern(t, engine, schemas) for t in data.get('not_drawn', [])]
        self.not_drawn = {n for n in tables if any(p.is_table(n) for p in out)}
        self.pictures = []
        for picture in data['pictures']:
            groups, name = {}, picture['name']
            for label, texts in picture['groups'].items():
                groups[label] = [find(t) for t in texts]
                self.missing += [f'{name}: `{t}` is no table of the schema' for t, n in zip(texts, groups[label]) if n is None]
                groups[label] = [n for n in groups[label] if n]
            drawn = Counter(n for g in groups.values() for n in g)
            problems += [f'{name}: {n} is there twice' for n, times in drawn.items() if times > 1]
            problems += [f'{name}: {n} is under not_drawn too' for n in drawn if n in self.not_drawn]
            if not drawn:
                problems.append(f'{name}: the schema holds none of its tables')
            self.pictures.append((name, picture['title'], {g: ns for g, ns in groups.items() if ns}))
        self.links = []
        for link in data.get('links', []):
            ends = [find_column(link[end]) for end in ('from', 'to')]
            self.missing += [f'links: `{link[end]}` is no column of the schema' for end, at in zip(('from', 'to'), ends) if not at]
            if all(ends):
                self.links.append(tuple(ends))
        if problems:
            raise CannotRate(f'{PLAN}: ' + '; '.join(problems))


# A picture ----------------------------------------------------------------------------------------------------------

def short(kind):
    """A type as it is usually written: the long names of PostgreSQL widen every table."""
    kind = re.sub(r'^timestamp(\(\d\))? with time zone', r'timestamptz\1', kind)
    return re.sub(r'^(timestamp|time)(\(\d\))? without time zone', r'\1\2', kind)


def width_for(label, fields):
    """The width to ask for where the name with its marks is wider than the columns, or None. Archify 3.3 widens a
    table to its columns and not to its name, and refuses it; these are its measures, rounded up."""
    def wide(text, size):
        return sum(2 if ord(c) > 0x10FF else 1 for c in text) * size * 0.6
    head = wide(label, 13) + 42
    rows = max((wide(f['name'], 11) + wide(f['type'], 10.5) + 8 for f in fields), default=0) + 24 + 3 * 30
    return math.ceil(max(head, rows)) if head > rows - 3 * 30 else None


def ids_of(tables):
    """{table: an id archify takes}, the same in every run."""
    ids = {}
    for name in sorted(tables):
        wanted = 't_' + re.sub(r'[^A-Za-z0-9_-]', '_', name.removeprefix('public.'))
        number, chosen = 1, wanted
        while chosen in ids.values():
            number += 1
            chosen = f'{wanted}-{number}'
        ids[name] = chosen
    return ids


def shown(name):
    return name.removeprefix('public.')


def all_unique(table):
    """The sets of columns that are unique over all rows."""
    return [{p.column for p in i.parts} for i in table.indexes
            if i.unique and i.where is None and all(p.column for p in i.parts)]


def kept_from_null(table, primary):
    """The columns of the primary key that cannot hold NULL: all of them but on SQLite, where only a rowid cannot."""
    if table.engine != 'sqlite':
        return primary
    return {c for c in primary if primary == {c} and (table.columns.get(c) or {}).get('type', '').upper() == 'INTEGER'}


def draw(picture, plan, schema, rated, links):
    """The candidate of one picture."""
    name, title, groups = picture
    words, every = plan.words, rated['every']
    drawn = {n for g in groups.values() for n in g}
    ids = ids_of(every)
    of_table = {n: [f for f in rated['findings'] if f.table == n] for n in drawn}
    not_rated = dict(rated['not_rated'])
    entities, lines, arrows, guesses, out = [], [], False, False, False
    meant = {a for a, _ in links}
    for col, (group, names) in enumerate(groups.items()):
        for row, own in enumerate(names):
            table, refs, beside, keyed = every[own], {}, {}, set()
            joins = [(tuple(cs), parent, tuple(others), True) for cs, parent, others in table.keys]
            joins += [((a[1],), b[0], (b[1],), False) for a, b in links if a[0] == own]
            primary = {p.column for i in table.indexes if i.primary for p in i.parts}
            not_null = kept_from_null(table, primary)
            for columns, parent, others, declared in dict.fromkeys(joins):      # a key declared twice is one line
                if parent in drawn and parent != own:
                    free = any(table.columns[c].get('nullable') for c in columns if c in table.columns and c not in not_null)
                    one = declared and any(u <= set(columns) for u in all_unique(table))
                    line = {'from': ids[own], 'to': ids[parent], 'fromCardinality': 'one' if one else 'many',
                            'toCardinality': 'one', 'fromOptional': True, 'toOptional': free or not declared}
                    lines.append(line if declared else {**line, 'identifying': False, 'variant': 'dashed'})
                for number, column in enumerate(columns):
                    beside.setdefault(column, []).append(shown(parent))
                    keyed |= {column} if declared else set()
                    if declared and parent in drawn and number < len(others) and '.' not in others[number]:
                        refs.setdefault(column, f'{ids[parent]}.{others[number]}')
            fields = []
            for column, about in table.columns.items():
                rules = {f.rule for f in of_table[own] if column in f.columns}
                guess = 'C5' in rules and (own, column) not in meant
                guesses, arrows = guesses or guess, arrows or column in beside
                rules = ' '.join(r + ('?' if r == 'C5' and guess else '') for r in RULES if r in rules)
                # Archify takes the badge FK only where the parent is drawn, so the key is said in words.
                far = column in keyed and column not in refs
                out = out or far
                kind = ' '.join([short(about['type']), *(['FK'] if far else []), *(f'→ {p}' for p in dict.fromkeys(beside.get(column, []))),
                                 *([f'⚠ {rules}'] if rules else [])]).strip()
                key = [k for k, holds in (('pk', column in primary), ('fk', column in refs),
                                          ('uk', primary != {column} and column in table.single_keys())) if holds]
                fields.append({'name': column, 'type': kind, **({'key': key} if key else {}),
                               **({'references': refs[column]} if column in refs else {}), **({'emphasis': True} if rules else {})})
            counts = Counter(f.rule for f in of_table[own] if f.rule != 'C5')
            marks = ' '.join(f'{r}×{counts[r]}' for r in RULES if counts[r])
            label = shown(own) + (f' · {words["not rated"]}' if own in not_rated else f' · ⚠ {marks}' if marks else '')
            width = width_for(label, fields)
            entities.append({'id': ids[own], 'label': label, 'tag': group, 'row': row, 'col': col,
                             **({'width': width} if width else {}), 'attributes': fields})
    lines = [{'id': f'r{number}', **line} for number, line in enumerate(lines, 1)]
    return {'schema_version': 1, 'diagram_type': 'erd',
            'meta': {'title': title, 'locale': plan.language, 'output': f'{name}.html', 'quality_profile': 'standard',
                     **({'legend': {'entries': {k: {'label': v} for k, v in words['legend'].items()}}} if words['legend'] else {})},
            'layout': {'mode': 'grid', 'gapX': 88, 'gapY': 44}, 'entities': entities, 'relationships': lines,
            'cards': cards(plan, schema, rated, drawn, {f.rule for fs in of_table.values() for f in fs},
                           {'guess': guesses, 'arrow': arrows, 'out': out, 'dashed': any('variant' in line for line in lines)})}


def cards(plan, schema, rated, drawn, on_it, holds):
    """The text below a picture: what each rule on it means, and what the picture is."""
    words, means = plan.words, MEANS[plan.language]
    found = []
    for axis, label, dot in zip(dict.fromkeys(a.axis for a in RULES.values()), words['axes'], DOTS):
        items = [f'{r} ({words["weights"][about.weight]}): {means[r][0]}. {means[r][1]}' for r, about in RULES.items()
                 if r in on_it and about.axis == axis]
        if items:
            found.append({'dot': dot, 'title': label, 'items': items})
    stamp, engine = schema['stamp'], rated['engine']
    accepted = Counter(f.rule for _, moved in rated['accepted'] for f in moved if f.table in drawn)
    idle = [f'{r} ({means[r][0]})' for r, about in RULES.items() if engine not in about.engines]
    said = [words['built'].format(str(stamp.get('commit'))[:10], schema_rating.database_of(stamp))]
    said += [words[w].format(', '.join(sorted(schema_rating.LARAVEL_TIMES))) for w, true in (('marks', on_it), ('uncounted', 'C5' in on_it), *holds.items(), ('framework', rated['notes'])) if true]
    said += [words['without'].format(kit_schema.ENGINES[engine], '; '.join(idle))] if idle else []
    said += [words['accepted'].format(', '.join(f'{r}×{accepted[r]}' for r in RULES if accepted[r]))] if accepted else []
    return [*found, {'dot': 'slate', 'title': words['about'], 'items': said}]


def pictures(schema, rated, data):
    """({file name: text}, [what to say]) of a plan."""
    tables = {n: t for n, t in rated['every'].items() if not t.view}
    plan = Plan(data, rated['engine'], schema['stamp'].get('schemas') or [], tables)
    said, links = list(plan.missing), []
    for a, b in plan.links:
        ways = ((a, b), (b, a))       # a link written the wrong way round is the same link
        if any(list(columns) == [x[1]] and (parent, list(others)) == (y[0], [y[1]])
               for x, y in ways for columns, parent, others in tables[x[0]].keys):
            said.append(f'links: {shown(a[0])}.{a[1]} has a foreign key now, so the link is no longer needed')
        else:
            links.append((a, b))
    drawn = {n for _, _, groups in plan.pictures for g in groups.values() for n in g}
    left = {n for n, _ in rated['not_rated']} | plan.not_drawn
    said += [f'{shown(n)} is in no picture' for n in tables if n not in drawn | left]
    texts = {}
    for picture in plan.pictures:
        made = draw(picture, plan, schema, rated, links)
        if len(made['relationships']) > MANY_LINES:
            said.append(f'{picture[0]} has {len(made["relationships"])} lines, which are hard to tell apart past {MANY_LINES}: '
                        'cut it in two')
        texts[f'{picture[0]}.json'] = (json.dumps(made, ensure_ascii=False, indent=1) + '\n').encode()
    return texts, said


def twice(node):
    """The keys that a mapping of the plan gives more than once: YAML would keep the last and say nothing."""
    found, children = [], []
    if node.id == 'mapping':
        keys = Counter(k.value for k, _ in node.value if k.id == 'scalar')
        found, children = [k for k, times in keys.items() if times > 1], [x for pair in node.value for x in pair]
    elif node.id == 'sequence':
        children = node.value
    return found + [k for child in children for k in twice(child)]


def read_plan(path):
    from kit_doctor import load_yaml
    if not path.is_file():
        raise CannotRate(f'{PLAN} is missing. references/schema-pictures.md of the plugin tells how to write it')
    try:
        text = path.read_bytes().decode('utf-8-sig')
    except UnicodeDecodeError:
        raise CannotRate(f'{PLAN} is not saved as UTF-8')
    data, problem = load_yaml(text)
    if problem:
        raise CannotRate(f'{PLAN} {problem}')
    import yaml     # load_yaml has said so where it is not installed
    found = [f'`{k}` is given twice in one place' for k in twice(yaml.compose(text, Loader=yaml.SafeLoader))] + plan_problems(data)
    if found:
        raise CannotRate(f'{PLAN}: ' + '; '.join(found))
    return data


def main(argv=None):
    """A crash is never a verdict: it exits 2."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        return _main(argv)
    except CannotRate as exc:
        print(f'cannot draw: {exc}', file=sys.stderr)
    except Exception as exc:
        print(f'cannot draw: {type(exc).__name__}: {exc}', file=sys.stderr)
    return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', type=Path, default=Path('.'))
    ap.add_argument('--project', metavar='NAME', help='needed where the manifest lists several')
    ap.add_argument('--check', action='store_true', help='write nothing; exit 1 where a picture file is not right')
    args = ap.parse_args(argv)
    repo, root, name, entry, schema = schema_rating.load(args.repo, args.project)
    folder = root / FOLDER
    texts, said = pictures(schema, schema_rating.rate(schema, entry), read_plan(root / PLAN))
    if repo not in folder.resolve().parents:
        raise CannotRate(f'{FOLDER} leads out of the repository')
    behind = kit_schema.behind(repo, root, name)[0]
    said += ['the schema file is STALE: ' + '; '.join(behind)] if behind else []
    there = {p.name for p in folder.glob('*.json')}
    orphans = [f'{FOLDER}/{n} is in no plan' for n in sorted(there - set(texts))]
    if args.check:
        wrong = [f'{FOLDER}/{n} is {"not what a run would write" if n in there else "missing"}' for n, text in texts.items()
                 if n not in there or (folder / n).read_bytes().replace(b'\r\n', b'\n') != text]
        for line in [*wrong, *orphans]:
            print(f'WRONG {line}')
        for line in said:
            print(f'note: {line}')
        print('run schema_draw.py without --check to write them' if wrong else 'the pictures are current' if not orphans
              else 'delete the files above, or put them in the plan')
        return 1 if wrong or orphans else 0
    blocked = [n for n in texts if (folder / n).is_dir() or (folder / n).is_symlink()]
    if blocked:
        raise CannotRate(f'{FOLDER}/{blocked[0]} is not a file of its own')
    for n, text in texts.items():
        (folder / n).write_bytes(text)
        print(f'{FOLDER}/{n} written')
    for line in [*orphans, *said]:
        print(f'note: {line}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
