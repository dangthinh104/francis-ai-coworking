#!/usr/bin/env python3
"""Rate a project's schema file, docs/diagrams/schema.json, by named rules (specs 045 and 047).

Usage: schema_rating.py [--repo DIR] [--project NAME]

Reads the schema file and the entry `rating` of .claude/kit.yml as they stand on disk and prints a report:
the findings of each rule with its source, counted per rule, what a person accepted, and the rules that did
not run; where the entry names the tenant's column, whether tables, links and indexes keep to it. It needs no Docker and no database. The rules: references/schema-rating.md of the plugin.

Exit 0 when the report was printed, whatever it found. Exit 2 when there is nothing to rate.
"""
import argparse
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kit-init' / 'scripts'))
import kit_schema  # noqa: E402

ALL = tuple(kit_schema.ENGINES)
MY = ('mysql', 'mariadb')
ONLY_PG = 'it speaks of a type of PostgreSQL'
ONLY_MY = 'it speaks of MySQL and MariaDB'
WIKI = "PostgreSQL wiki, Don't Do This"
# `without` says why the rule does not run on an engine that is not among `engines`.
Rule = namedtuple('Rule', 'axis says engines source weight without')
RULES = {
    'Q1': Rule('query speed', 'a foreign key that no key or index covers', ('postgresql', 'sqlite'),
               'PostgreSQL manual 5.5.5; SQLite, Foreign Key Support, 3', 'risk',
               'InnoDB makes the index of a foreign key itself'),
    'Q2': Rule('query speed', 'an index that another index begins with', ALL,
               'SchemaCrawler, LinterRedundantIndexes', 'review', ''),
    'C1': Rule('consistency', 'a foreign key whose type differs from that of the column it points to',
               ('postgresql', 'sqlite'), 'SchemaCrawler, LinterForeignKeyMismatch', 'defect',
               'InnoDB refuses a foreign key whose integer types differ'),
    'C2': Rule('consistency', 'a unique key of several columns that lets rows with NULL in twice', ALL,
               'SchemaCrawler, LinterNullColumnsInIndex', 'review', ''),
    'C3': Rule('consistency', 'a timestamp with no time zone', ('postgresql',), WIKI, 'risk', ONLY_PG),
    'C4': Rule('consistency', 'a unique key that counts deleted rows', ALL, 'kit rule', 'review', ''),
    'C5': Rule('consistency', 'a column that seems to point to another table, with no foreign key', ALL,
               'Karwin, SQL Antipatterns, Keyless Entry', 'candidate', ''),
    'C6': Rule('consistency', 'a table with no primary key', ALL, 'SchemaCrawler, LinterTableWithNoPrimaryKey',
               'defect', ''),
    'C7': Rule('consistency', 'a table on a storage engine that keeps no foreign key', MY,
               'MySQL manual, FOREIGN KEY Constraints; MariaDB, Foreign Keys', 'risk', ONLY_MY),
    'B1': Rule('good practice', 'a pair of type and id that can point to any table', ALL,
               'Karwin, SQL Antipatterns, Polymorphic Associations', 'review', ''),
    'B2': Rule('good practice', 'numbered columns', ALL, 'Karwin, SQL Antipatterns, Multicolumn Attributes',
               'review', ''),
    'B3': Rule('good practice', 'serial in place of an identity column', ('postgresql',), WIKI, 'review', ONLY_PG),
    'B4': Rule('good practice', 'money in a type that rounds', ALL, 'Karwin, SQL Antipatterns, Rounding Errors',
               'defect', ''),
    'B5': Rule('good practice', 'text in utf8mb3, which holds no character of four bytes', MY,
               'MySQL manual, The utf8mb3 Character Set', 'risk', ONLY_MY),
}
# Rule -> engines on which an independent reader judged at least five findings (045/SC-003).
MEASURED = {rule: ('postgresql',) for rule in ('Q1', 'Q2', 'C3', 'C5', 'C6', 'B2', 'B3')}
TENANT = {      # 047: no axis, and not counted with the rules above
    'T1': Rule('', 'a shared table, or a tenant table where the column may be NULL', ALL, 'kit rule', 'defect', ''),
    'T2': Rule('', 'a foreign key from a tenant table to a tenant table that is not over the tenant', ALL,
               'kit rule', 'risk', ''),
    'T3': Rule('', 'a tenant table with no key or index over all rows that begins with the column', ALL,
               'kit rule', 'risk', ''),
    'T4': Rule('', 'a unique key of a tenant table, not its primary key, that does not hold the column', ALL,
               'kit rule', 'review', ''),
}
# Rule -> engines on which a reader who did not write the rules judged its findings (047/SC-002).
MEASURED_T = {rule: ('postgresql',) for rule in ('T1', 'T2', 'T3', 'T4')}
LARAVEL_TABLES = {'migrations', 'sessions', 'cache', 'cache_locks', 'jobs', 'job_batches', 'failed_jobs',
                  'password_reset_tokens', 'personal_access_tokens'}
LARAVEL_TIMES = {'created_at', 'updated_at', 'deleted_at', 'email_verified_at'}
MONEY = {'amount', 'price', 'cost', 'fee', 'salary', 'revenue'}
NO_KEYS = {'myisam', 'aria', 'memory', 'csv', 'archive'}

Part = namedtuple('Part', 'column prefix options text')         # column is None for an expression
Index = namedtuple('Index', 'name parts unique primary where method tail include')
Finding = namedtuple('Finding', 'rule table columns said')


class CannotRate(Exception):
    """Exit 2."""


# Reading definitions ------------------------------------------------------------------------------------------------

QUOTED = r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\]"""
COMMENT = re.compile(QUOTED + r'|--[^\n]*|/\*.*?\*/', re.S)
BUILT_IN = re.compile(r'smallint|integer|bigint|numeric|real|double precision|text|character( varying)?|uuid|date|bytea|'
                      r'(timestamp|time) with(out)? time zone|boolean|inet|oid|"char"|name')
NAME = r'''(?:"((?:[^"]|"")+)"|`((?:[^`]|``)+)`|\[([^\]]+)\]|([^\W\d][\w$]*))'''


def split(text):
    """The parts of `text` between its top-level commas."""
    parts, depth, start = [], 0, 0
    for found in re.finditer(QUOTED + r'|[(),]', text):
        mark = found.group()
        if mark == '(':
            depth += 1
        elif mark == ')':
            depth -= 1
        elif mark == ',' and depth == 0:
            parts.append(text[start:found.start()])
            start = found.end()
    return [p.strip() for p in [*parts, text[start:]]]


def group(text):
    """(what the first parentheses of `text` hold, what follows them), or (None, text)."""
    depth, start = 0, None
    for found in re.finditer(QUOTED + r'|[()]', text):
        if found.group() == '(':
            depth += 1
            start = found.end() if start is None else start
        elif found.group() == ')':
            depth -= 1
            if depth == 0:
                return text[start:found.start()], text[found.end():]
    return None, text


def name_at(text):
    """(the name `text` begins with, the rest), or (None, text)."""
    found = re.match(NAME, text)
    if not found:
        return None, text
    quoted = next((g for g in found.groups()[:3] if g is not None), None)
    name = found.group(4) if quoted is None else quoted.replace('""', '"').replace('``', '`')
    return name, text[found.end():]


def part(text, my):
    column, rest = name_at(text)
    prefix = re.match(r'\((\d+)\)', rest) if my else None
    if prefix:
        rest = rest[prefix.end():]
    if column is None or not re.fullmatch(r'(\s+[\w".]+)*\s*', rest):
        return Part(None, None, '', text)
    options = ' '.join(w for w in rest.upper().split() if w != 'ASC')
    return Part(column, prefix.group(1) if prefix else None, options, text)


def index_of(definition, primary, name, my=False):
    """The Index a definition describes, or None."""
    method = next((m for m in re.finditer(QUOTED + r'|\bUSING\s+(\w+)\s*\(', definition, re.I) if m.group(1)), None)
    inside, rest = group(definition)
    if inside is None:
        return None
    where = re.search(r'\bWHERE\b(.*)$', rest, re.I | re.S)
    tail = ' '.join((rest[:where.start()] if where else rest).upper().split())
    kind = re.match(r'(FULLTEXT|SPATIAL)\b', definition, re.I) or method
    kind = kind.group(1).lower() if kind else 'btree'
    parser = re.search(r'\bWITH PARSER (\S+)', tail)      # two parsers make two indexes
    include = re.match(r'INCLUDE\b', tail)
    unique = primary or re.match(r'(CREATE\s+)?UNIQUE\b', definition, re.I) is not None
    return Index(name, [part(p, my) for p in split(inside)], unique, primary, where.group(1).strip() if where else None,
                 f'{kind} {parser.group(1)}' if parser else kind, tail, group(tail)[0] if include else '')


def without_comments(text):
    """SQLite keeps a definition as its author wrote it."""
    return COMMENT.sub(lambda m: ' ' if m.group().startswith(('--', '/*')) else m.group(), text)


class Table:
    def __init__(self, data, engine):
        self.name, self.data, self.engine = data['name'], data, engine
        self.bare = self.name.split('.', 1)[-1] if engine == 'postgresql' else self.name
        self.view = 'VIEW' in data['type'].upper()
        self.definition = data.get('def') or ''
        if engine == 'sqlite':
            self.definition = without_comments(self.definition)
        self.columns = {c['name']: c for c in data.get('columns') or []}
        self.spelled = {c.lower(): c for c in self.columns} if engine == 'sqlite' else {}
        # MariaDB gives no definition of a SYSTEM VERSIONED table.
        self.in_part = engine in MY and not self.view and not self.definition
        storage = re.search(r'\n\)[^\n]*? ENGINE=(\w+)', self.definition)
        self.storage = storage.group(1) if storage else ''
        self.primary = next((c for c in data.get('constraints') or [] if c['type'] == 'PRIMARY KEY'), None)
        self.keys = []          # its foreign keys, as (columns, parent table, parent columns)
        inside = [] if self.view or engine == 'postgresql' or not self.definition else split(group(self.definition)[0] or '')
        # The definition of each column, on an engine whose file holds the table's.
        self.lines = {self.own(name): rest for name, rest in map(name_at, inside) if name}
        self.indexes = [] if self.view else self.read_indexes(inside if engine in MY else [])

    def own(self, name):
        """The column as the table spells it: SQLite does not tell a capital from a small letter."""
        return self.spelled.get(name.lower(), name) if name else name

    def named_in(self, expression):
        """The columns an expression names."""
        text = re.sub(r"'(?:[^']|'')*'|::\s*[\w ]+", ' ', expression)
        names = (self.own(name_at(m.group())[0]) for m in re.finditer(NAME, text))
        return [n for n in dict.fromkeys(names) if n in self.columns]

    def read_indexes(self, lines):
        found = []
        for line in lines:          # MySQL and MariaDB: the reader's own list loses too much
            if line.startswith('PRIMARY KEY '):
                found.append(index_of(line, True, 'PRIMARY', my=True))
            elif re.match(r'((UNIQUE|FULLTEXT|SPATIAL) )?KEY `', line):
                at = line.index('`')
                name, rest = name_at(line[at:])     # a name may hold parentheses
                found.append(index_of(line[:at] + rest, False, name, my=True))
        own = self.primary['name'] if self.primary else None
        if not lines:
            for index in self.data.get('indexes') or []:
                primary = index['def'].startswith('PRIMARY KEY') or own not in (None, '-') and index['name'] == own
                text = without_comments(index['def']) if self.engine == 'sqlite' else index['def']
                found.append(index_of(text, primary, index['name']))
        if self.primary and not any(i and i.primary for i in found):    # INTEGER PRIMARY KEY of SQLite has no index
            found.append(index_of(self.primary['def'], True, 'the primary key'))
        hashed = self.storage.lower() == 'memory'
        # The reader writes a name with a space without its quotes in a key of SQLite or MariaDB.
        return [i._replace(parts=[Part(p.text, None, '', p.text) if p.text in self.columns
                                  else p._replace(column=self.own(p.column)) for p in i.parts],
                           method='hash' if hashed and 'USING BTREE' not in i.tail else i.method) for i in found if i]

    def single_keys(self):
        """The columns that are a whole unique key by themselves."""
        return {i.parts[0].column for i in self.indexes if i.unique and i.where is None and len(i.parts) == 1} - {None}

    def made_from(self, column, word):
        """Is `column` a generated one whose expression names `word`?"""
        said = (self.columns.get(column) or {}).get('extra_def') or self.lines.get(column, '')
        if self.in_part and 'GENERATED' in said.upper():
            return True         # from what, the file does not say: accuse nobody
        made = re.search(r'\bAS\b(.*)', said, re.I | re.S)     # MariaDB gives it without parentheses
        return bool(made and re.search(rf'\b{word}\b', made.group(1), re.I))


def plain(kind, engine):
    """A type without length or precision, so that the names of one type are one (C1, C5)."""
    kind = ' '.join(re.sub(r'\([^)]*\)', ' ', kind.lower()).split())
    if engine != 'sqlite':
        return kind             # these databases give each type one name
    for words, name in ((('int',), 'integer'), (('char', 'clob', 'text'), 'text'), (('blob',), 'blob'),
                        (('real', 'floa', 'doub'), 'real')):        # SQLite, Datatypes, 3.1
        if any(w in kind for w in words):
            return name
    return 'numeric' if kind else 'blob'


def rounds(kind, engine):
    kind = kind.lower()
    if engine == 'sqlite':
        return 'int' not in kind and re.search(r'real|floa|doub|dec|num|money', kind) is not None
    return re.match(r'(real|double|float)\b', kind) is not None


# The rules ----------------------------------------------------------------------------------------------------------

def unwrapped(text):
    """`text` without the parentheses that hold all of it."""
    text = text.strip()
    while text.startswith('('):
        inside, rest = group(text)
        if inside is None or rest.strip():
            break
        text = inside.strip()
    return text


def apart(text, word):
    """The parts of a condition between the top-level ANDs, or ORs."""
    parts, depth, start = [], 0, 0
    for found in re.finditer(QUOTED + rf'|[()]|\b{word}\b', text, re.I):
        mark = found.group()
        if mark in '()':
            depth += 1 if mark == '(' else -1
        elif mark.upper() == word and depth == 0:
            parts.append(text[start:found.start()])
            start = found.end()
    return [*parts, text[start:]]


def asks_not_null(text):
    """The column of `column IS NOT NULL`, or None."""
    name, rest = name_at(unwrapped(text))
    return name if name and re.fullmatch(r'\s*(IS\s+NOT\s+NULL|NOT\s*NULL)\s*', rest, re.I) else None


def not_null(where):
    """The columns that hold no NULL in any row a WHERE lets through: asked for, or compared with something."""
    where = unwrapped(where)
    if re.search(r'\bCASE\b', where, re.I):
        return set()
    for word, joined in (('OR', set.intersection), ('AND', set.union)):
        parts = apart(where, word)
        if len(parts) > 1:
            return joined(*map(not_null, parts))
    asked = asks_not_null(where)
    if asked:
        return {asked}
    left = re.match(r'\(([^()]+)\)(.*)', where, re.S)          # PostgreSQL writes (status)::text = ...
    name, rest = name_at(left.group(1) + left.group(2) if left else where)
    compared = re.match(r'(::[\w ]+)?\s*([=<>!~]|(NOT\s+)?(IN|LIKE|GLOB|BETWEEN)\b)', rest, re.I)
    return {name} if name and compared else set()


def q1(table, tables, money):
    def covered(columns, index):
        first = index.parts[:len(columns)]
        if {p.column for p in first} != set(columns):
            return False
        asked = {table.own(asks_not_null(w)) for w in apart(unwrapped(index.where), 'AND')} if index.where else set()
        return asked <= set(columns)
    for columns, parent, _ in table.keys:
        if not any(covered(columns, i) for i in table.indexes):
            yield columns, f'points to {parent}'


def q2(table, tables, money):
    def key(i):
        return [(p.column, p.prefix, p.options) for p in i.parts]

    # An exclusion constraint of PostgreSQL is an index too, and it does more than serve a search.
    rules = {c['name'] for c in table.data.get('constraints') or [] if (c.get('def') or '').startswith('EXCLUDE')}

    def simple(i):
        return not i.unique and i.where is None and all(p.column for p in i.parts) and i.name not in rules
    for i in filter(simple, () if table.in_part else table.indexes):
        for j in table.indexes:
            same = len(i.parts) == len(j.parts)
            if j is i or j.where is not None or i.method != j.method or key(j)[:len(i.parts)] != key(i):
                continue
            if re.search(r'\b(INVISIBLE|IGNORED)\b', j.tail):
                continue        # no search uses it
            if i.include and not (same and i.include == j.include):
                continue        # it holds columns the other one does not
            if not same and i.method.split()[0] in ('fulltext', 'spatial', 'hash'):
                continue        # such an index serves all its columns or none
            if same and simple(j) and i.include == j.include and i.name < j.name:
                continue        # the other one is reported
            how = 'the same as' if same and i.include == j.include else 'the beginning of'
            yield [p.column for p in i.parts], f'`{i.name}` is {how} `{j.name}`'
            break


def c1(table, tables, money):
    def differ(own, its):
        own, its = plain(own, table.engine), plain(its, table.engine)
        # A type the project made may be a domain over the other one, and the file does not say.
        return own != its and (table.engine == 'sqlite' or bool(BUILT_IN.fullmatch(own) and BUILT_IN.fullmatch(its)))
    for columns, parent, others in table.keys:
        there = tables.get(parent)
        said = [f'{a} is {table.columns[a]["type"] or "of no type"}, and {parent}.{b} is {there.columns[b]["type"] or "of no type"}'
                for a, b in zip(columns, others) if there and a in table.columns and b in there.columns
                and differ(table.columns[a]['type'], there.columns[b]['type'])]
        if said:
            yield columns, '; '.join(said)


def said_of(index):
    return f'`{index.name}` ({", ".join(p.text for p in index.parts)})'


def c2(table, tables, money):
    never = {p.column for i in table.indexes if i.primary for p in i.parts}
    for i in table.indexes:
        if not i.unique or i.primary or len(i.parts) < 2 or 'NULLS NOT DISTINCT' in i.tail:
            continue
        left = set(map(table.own, not_null(i.where))) if i.where else set()
        found = [p.column for p in i.parts if p.column and p.column not in never | left
                 and (table.columns.get(p.column) or {}).get('nullable') and not table.made_from(p.column, 'deleted_at')]
        if found:
            yield found, said_of(i)


def c3(table, tables, money):
    for name, column in table.columns.items():
        if re.fullmatch(r'timestamp(\(\d\))? without time zone(\[\])?', column['type']):
            yield [name], column['type']


def c4(table, tables, money):
    if 'deleted_at' not in table.columns:
        return
    own = {p.column for i in table.indexes if i.primary for p in i.parts}
    for i in table.indexes:
        columns = [p.column for p in i.parts if p.column]
        if not i.unique or i.primary or own and own <= set(columns):
            continue
        if not re.search(r'\bdeleted_at\b', ' '.join([i.where or '', *(p.text for p in i.parts)]), re.I) \
                and not any(table.made_from(c, 'deleted_at') for c in columns):
            named = [c for p in i.parts for c in ([p.column] if p.column else table.named_in(p.text))]
            yield list(dict.fromkeys(named)), said_of(i)


def c5(table, tables, money):
    has = {c for columns, _, _ in table.keys for c in columns} | table.single_keys()
    for name, column in table.columns.items():
        stem = name[:-3]
        if not name.endswith('_id') or not stem or name in has or f'{stem}_type' in table.columns:
            continue
        found = []
        for other in tables.values():
            for key in sorted(other.single_keys() & set(other.columns)) if other is not table else ():
                if plain(other.columns[key]['type'], table.engine) == plain(column['type'], table.engine) \
                        and (key == name or other.bare in (stem, stem + 's', stem + 'es')):
                    found.append(f'{other.name}.{key}')
        if found:
            yield [name], 'to ' + ' or '.join(found) + '?'


def c6(table, tables, money):
    if not table.primary and not re.search('VIRTUAL|FOREIGN', table.data['type'].upper()):    # these can declare none
        yield [], 'no primary key'


def c7(table, tables, money):
    if table.storage.lower() in NO_KEYS:
        yield [], f'ENGINE={table.storage}'


def b1(table, tables, money):
    keyed = {c for columns, _, _ in table.keys for c in columns}
    for name in table.columns:
        its = name[:-5] + '_id'
        if name.endswith('_type') and name[:-5] and its in table.columns and its not in keyed:
            yield [name, its], 'no foreign key is declared on it'


def b2(table, tables, money):
    runs = {}
    for name, column in table.columns.items():
        found = re.fullmatch(r'(.*?[^\W\d_])(_?)(\d+)', name)
        if found:
            kind = plain(column['type'], table.engine)
            runs.setdefault((found.group(1), found.group(2), kind), {})[int(found.group(3))] = name
    for (stem, _, kind), numbers in runs.items():
        if stem in table.columns and plain(table.columns[stem]['type'], table.engine) == kind:
            numbers.setdefault(1, stem)
        run = []
        for number in [*sorted(numbers), None]:
            if run and number != run[-1] + 1:
                if len(run) > 1:
                    yield [numbers[n] for n in run], f'{len(run)} columns of one kind'
                run = []
            run.append(number)


def b3(table, tables, money):
    used = [c.get('default') for t in tables.values() for c in t.columns.values()]
    for name, column in table.columns.items():
        made = column.get('default') or ''
        # A sequence that several columns share was made by hand, unless it bears the name serial gives.
        if made.startswith('nextval(') and (used.count(made) == 1 or f'{table.bare}_{name}_seq' in made):
            yield [name], column['type']


def b4(table, tables, money):
    for name, column in table.columns.items():
        if rounds(column['type'], table.engine) and (
                (table.name, name) in money or MONEY & set(name.lower().split('_'))):
            yield [name], column['type']


def b5(table, tables, money):
    old = ('utf8', 'utf8mb3')
    found = re.search(r'\n\)[^\n]*? CHARSET=(\w+)', table.definition)
    whole = bool(found and found.group(1) in old)
    columns = []
    for name, line in table.lines.items():
        if name in table.columns and re.match(r'\s*((var|tiny|medium|long)?(char|text)\b|(enum|set)\()', line, re.I):
            own = re.search(r'\bCHARACTER SET (\w+)', line)
            if own.group(1) in old if own else whole:
                columns.append(name)
    if columns:
        yield columns, 'the character set of the table' if whole else 'the character set of these columns'


RUN = {'Q1': q1, 'Q2': q2, 'C1': c1, 'C2': c2, 'C3': c3, 'C4': c4, 'C5': c5, 'C6': c6, 'C7': c7,
       'B1': b1, 'B2': b2, 'B3': b3, 'B4': b4, 'B5': b5}


# The entry ----------------------------------------------------------------------------------------------------------

class Pattern:
    """`table` or `table.column`, where * crosses no dot (045, Terms)."""

    def __init__(self, text, engine, schemas):
        pieces = text.split('.')
        if engine == 'postgresql':
            if len(pieces) == 1 or len(pieces) == 2 and pieces[0] not in schemas:
                pieces = ['public', *pieces]
            pieces = ['.'.join(pieces[:2]), *pieces[2:]]
        self.text, self.table = text, self.shape(pieces[0])
        self.column = self.shape('.'.join(pieces[1:])) if len(pieces) > 1 else None

    @staticmethod
    def shape(text):
        return re.compile('[^.]*'.join(re.escape(p) for p in text.split('*')))

    def is_table(self, table):
        return self.column is None and self.table.fullmatch(table) is not None

    def is_column(self, table, column):
        return self.column is not None and bool(self.table.fullmatch(table) and self.column.fullmatch(column))


def covers(patterns, finding):
    return any(p.is_table(finding.table) for p in patterns) or bool(finding.columns) and all(
        any(p.is_column(finding.table, c) for p in patterns) for c in finding.columns)


def rate(schema, entry):
    """Everything the report says, as a dict."""
    engine = schema['stamp']['engine']
    every = {t['name']: Table(t, engine) for t in schema['tables']}
    schemas = schema['stamp'].get('schemas') or []

    def patterns(texts):
        return [Pattern(t, engine, schemas) for t in texts]
    leave_out, money = patterns(entry.get('leave_out', [])), patterns(entry.get('money', []))
    laravel = entry.get('framework') == 'laravel'
    tables, not_rated = {}, []
    for name, table in every.items():
        out = [p.text for p in leave_out if p.is_table(name)]
        why = 'a view' if table.view else 'a table of Laravel' if laravel and table.bare in LARAVEL_TABLES else \
            f'left out by `{out[0]}`' if out else None
        if why:
            not_rated.append((name, why))
        else:
            tables[name] = table
    for relation in schema['relations']:
        if relation['table'] in every:
            every[relation['table']].keys.append(
                (relation['columns'], relation['parent_table'], relation['parent_columns']))
    for table in every.values():        # the reader drops a relation to a schema it does not read
        known = {(tuple(columns), parent) for columns, parent, _ in table.keys}
        table.keys += [(c['columns'], c.get('referenced_table') or 'a table of another schema', c.get('referenced_columns') or [])
                       for c in table.data.get('constraints') or []
                       if c['type'] == 'FOREIGN KEY' and c.get('columns')
                       and (tuple(c['columns']), c.get('referenced_table') or 'a table of another schema') not in known]
    columns = [(n, c) for n, t in every.items() for c in t.columns]
    idle = [f'`{p.text}` of leave_out matches no table' for p in leave_out if not any(map(p.is_table, every))]
    idle += [f'`{p.text}` of money matches no column' for p in money if not any(p.is_column(*c) for c in columns)]
    of_money = {c for c in columns if any(p.is_column(*c) for p in money)}

    findings, notes = [], {}
    for rule, about in RULES.items():
        for name in sorted(tables) if engine in about.engines else ():
            for found, said in RUN[rule](tables[name], every, of_money):
                if laravel and (rule == 'C3' and found[0] in LARAVEL_TIMES
                                or rule == 'B3' and (found[0], said) == ('id', 'bigint')):
                    notes[rule] = notes.get(rule, 0) + 1
                else:
                    findings.append(Finding(rule, name, found, said))
    accepted, all_found = [], findings
    for item in kit_schema.accepted_of(entry):
        if item['rule'] not in RULES:
            continue        # a rule of the tenant: tenant() takes it
        on = patterns(item['on']) if 'on' in item else None
        moved = [f for f in findings if f.rule == item['rule'] and (on is None or covers(on, f))]
        findings = [f for f in findings if f not in moved]
        if moved:
            accepted.append((item, moved))
        else:
            where = ', '.join(f'`{t}`' for t in item['on']) if on else 'the whole project'
            again = any(f.rule == item['rule'] and (on is None or covers(on, f)) for f in all_found)
            idle.append(f'accepted: {item["rule"]} on {where} covers '
                        + ('only what an item above it accepts' if again else 'no finding'))
    found = {'engine': engine, 'every': every, 'tables': tables, 'not_rated': not_rated, 'idle': idle,
             'findings': findings, 'notes': notes, 'accepted': accepted}
    if 'tenant' in entry:
        found['tenant'] = tenant(entry, every, tables, patterns, idle)
    return found


# The tenant (047) ---------------------------------------------------------------------------------------------------

def over(column, columns, parent, others):
    """Does a foreign key hold the tenant's column on both sides, in the same place?"""
    return any(a == column and b == parent.own(column) for a, b in zip(columns, others))


def searchable(index, column):
    """Does an index serve a search by the column over all rows?"""
    return index.where is None and bool(index.parts) and index.parts[0].column == column \
        and index.method.split()[0] not in ('fulltext', 'spatial') and not re.search(r'\b(INVISIBLE|IGNORED)\b', index.tail)


def holds(table, index, column):
    return any(p.column == column or p.column is None and column in table.named_in(p.text) for p in index.parts)


def tenant(entry, every, tables, patterns, idle):
    """What the section on the tenant says, or why it cannot be written (FR-007)."""
    part = entry['tenant']
    name, own = part['column'], patterns([part['table']])[0]
    without = [(item, patterns([item['on']])[0]) for item in kit_schema.without_of(part)]
    idle += [f'`{item["on"]}` of tenant.without matches no table' for item, p in without if not any(map(p.is_table, tables))]
    found = {'column': name, 'table': part['table'], 'without': [], 'tables': [], 'findings': [], 'listed': [],
             'accepted': [], 'missing': None}
    owners = [n for n in every if own.is_table(n)]
    if not owners:
        found['missing'] = f'the table of the tenants, `{part["table"]}`, is not in the schema file'
    elif not any(t.own(name) in t.columns for t in every.values()):
        found['missing'] = f'the column `{name}` is in no table of the schema file'
    if found['missing']:
        return found
    found['without'] = [(n, next(i['why'] for i, p in without if p.is_table(n))) for n in sorted(tables)
                        if n not in owners and any(p.is_table(n) for _, p in without)]
    apart = {n for n, _ in found['without']}
    rated = {n: t for n, t in tables.items() if n not in owners and n not in apart}
    marked = {n for n, t in rated.items() if t.own(name) in t.columns}
    found['tables'] = sorted(marked)
    findings = []
    for n in sorted(rated):
        table = rated[n]
        column = table.own(name)
        if n not in marked:
            findings.append(Finding('T1', n, [], f'it has no column `{name}`'))
            continue
        if table.columns[column].get('nullable'):
            findings.append(Finding('T1', n, [column], 'it may be NULL'))
        for columns, parent, others in table.keys:
            if parent in marked and not over(column, columns, rated[parent], others):
                findings.append(Finding('T2', n, columns, f'points to {parent} ({", ".join(others)}), and the key does not hold `{name}`'))
        if not any(searchable(i, column) for i in table.indexes):
            findings.append(Finding('T3', n, [column], 'no key or index over all rows begins with it'))
        found['listed'] += [Finding('T4', n, [p.column or p.text for p in i.parts], said_of(i) + (f' where {i.where}' if i.where else ''))
                            for i in table.indexes if i.unique and not i.primary and not holds(table, i, column)]
    for item in kit_schema.accepted_of(entry):
        if item['rule'] in RULES:
            continue
        on = patterns(item['on']) if 'on' in item else None
        moved = [f for f in findings if f.rule == item['rule'] and (on is None or covers(on, f))]
        findings = [f for f in findings if f not in moved]
        if moved:
            found['accepted'].append((item, moved))
        else:
            where = ', '.join(f'`{t}`' for t in item['on']) if on else 'the whole project'
            idle.append(f'accepted: {item["rule"]} on {where} covers no finding of the tenant left')
    found['findings'] = findings
    return found


# The report ---------------------------------------------------------------------------------------------------------

def shown(finding):
    columns = f' ({", ".join(finding.columns)})' if finding.columns else ''
    return f'- `{finding.table}`{columns}: {finding.said}'


def database_of(stamp):
    label, version = kit_schema.ENGINES[stamp['engine']], str(stamp.get('database_version'))
    return version if version.startswith(label) else f'{label} {version}'


def report(name, schema, found, behind):
    stamp, engine = schema['stamp'], found['engine']
    label = kit_schema.ENGINES[engine]
    lines = [f'# Rating of the schema of {name}', '',
             f'Built from commit {str(stamp.get("commit"))[:10]} on {database_of(stamp)}. {len(found["tables"])} tables rated.', '',
             'It speaks of what the migrations build, not of the database in production.']
    if behind[0]:
        lines += ['', 'STALE: ' + '; '.join(behind[0]) + '. Build the schema file again before acting on this.']
    elif behind[1]:
        lines += ['', f'Not known whether the schema file is current: {behind[1]}.']
    run = {r: a for r, a in RULES.items() if engine in a.engines}
    counted = [f for f in found['findings'] if f.rule != 'C5']
    lines += ['', '## Counts', '']
    for axis in dict.fromkeys(a.axis for a in RULES.values()):
        lines.append(f'- {axis}: ' + ', '.join(f'{r} {sum(f.rule == r for f in counted)}'
                                               for r, a in run.items() if a.axis == axis and r != 'C5'))
    clean = len(set(found['tables']) - {f.table for f in counted})
    lines += ['', f'{clean} of {len(found["tables"])} tables have no finding.']
    if any(f.rule in ('Q1', 'Q2') for f in counted):
        lines += ['', 'The file holds no rows: Q1 and Q2 say where to look, not what is slow.']
    lines += ['', '## Findings']
    if not counted:
        lines += ['', 'None.']
    for rule, about in run.items():
        its = [f for f in counted if f.rule == rule]
        if its:
            lines += ['', f'### {rule}: {about.says}', '', f'Weight: {about.weight}. Source: {about.source}.', '',
                      *map(shown, its)]
    guesses = [f for f in found['findings'] if f.rule == 'C5']
    if guesses:
        about = RULES['C5']
        lines += ['', f'## Candidates, C5: {about.says}', '',
                  f'Not counted: a person confirms each. Source: {about.source}.', '', *map(shown, guesses)]
    if found['notes']:
        lines += ['', '## Written by Laravel itself', '', 'Not counted.', '',
                  *(f'- {r}, {RULES[r].says}: {n} columns. Source: {RULES[r].source}.' for r, n in found['notes'].items())]
    if found['accepted']:
        lines += ['', '## Accepted', '', 'Not counted.']
        for item, moved in found['accepted']:
            lines += ['', f'{item["rule"]}, {RULES[item["rule"]].says}: {item["why"]} ({item["by"]}, {item["date"]})', '',
                      *map(shown, moved)]
    lines += ['', '## Rules', '']
    lines += [f'- {r} did not run on {label}: {a.without}.' for r, a in RULES.items() if r not in run]
    new = [r for r in run if engine not in MEASURED.get(r, ())]
    if new:
        lines.append(f'- Not yet measured on {label}: {", ".join(new)}. The projects at hand gave fewer than five '
                     'findings of each to judge, so it is proven on made examples only.')
    in_part = [n for n, t in found['tables'].items() if t.in_part]
    if in_part:
        lines.append('- The file holds no definition of these tables, so Q2, C7 and B5 were not checked on them: '
                     + ', '.join(f'`{n}`' for n in in_part) + '.')
    if 'tenant' in found:
        lines += tenant_section(found['tenant'], engine)
    if found['not_rated']:
        lines += ['', '## Not rated', '', *(f'- `{n}`: {why}' for n, why in found['not_rated'])]
    if found['idle']:
        lines += ['', '## In the entry, and covering nothing', '', *(f'- {i}' for i in found['idle'])]
    return '\n'.join(lines)


def tenant_section(found, engine):
    label = kit_schema.ENGINES[engine]
    lines = ['', '## The tenant', '']
    if found['missing']:
        return lines + [f'Not checked: {found["missing"]}.']
    lines += [f'The column `{found["column"]}`, the tenants in `{found["table"]}`. {len(found["tables"])} tenant tables.', '',
              'Triggers, row-level security and the code are not read: the schema file holds none of them. Each link '
              'of T2 may be held by one of them, and a person reads them to know.', '',
              '- ' + ', '.join(f'{r} {sum(f.rule == r for f in found["findings"])}' for r in kit_schema.TENANT_RULES)
              + f'; T4 {len(found["listed"])}, listed apart and not counted']
    if found['without']:
        lines += ['', 'Without the tenant, on purpose:', '', *(f'- `{n}`: {why}' for n, why in found['without'])]
    for rule in kit_schema.TENANT_RULES:
        its = [f for f in found['findings'] if f.rule == rule]
        if its:
            about = TENANT[rule]
            lines += ['', f'### {rule}: {about.says}', '', f'Weight: {about.weight}. Source: {about.source}.', '',
                      *map(shown, its)]
    if found['listed']:
        about = TENANT['T4']
        lines += ['', f'### T4: {about.says}', '', f'Not counted: a person decides whether each is meant for the whole '
                  f'database. Source: {about.source}.', '', *map(shown, found['listed'])]
    for item, moved in found['accepted']:
        lines += ['', f'Accepted, not counted: {item["rule"]}, {TENANT[item["rule"]].says}: {item["why"]} '
                  f'({item["by"]}, {item["date"]})', '', *map(shown, moved)]
    new = [r for r in TENANT if engine not in MEASURED_T.get(r, ())]
    if new:
        lines += ['', f'Not yet measured on {label}: {", ".join(new)}. These rules were proven on made examples only, '
                  'not on a project read by someone else: read their findings with more care.']
    return lines


def project_of(repo, name):
    """(name, root, its entry `rating`) as the manifest on disk holds them, or CannotRate."""
    from kit_doctor import load_manifest
    data, problem = load_manifest(repo)[:2]
    if problem:
        raise CannotRate(problem)
    projects = kit_schema.projects_of(data)
    if name is None and len(projects) == 1:
        name = projects[0].get('name')
    project = next((p for p in projects if p.get('name') == name), None)
    if project is None:
        raise CannotRate('name one project of the manifest with --project: '
                         + ', '.join(str(p.get('name')) for p in projects))
    wrong = kit_schema.rating_problems(project) if 'rating' in project else []
    if wrong:
        raise CannotRate('; '.join(wrong))
    root = project.get('root')
    whole = (repo / root).resolve() if isinstance(root, str) and '\0' not in root else None
    if whole is None or whole != repo and repo not in whole.parents:
        raise CannotRate(f'{name}: root must be a path inside the repository')
    return name, whole, project.get('rating', {})


def load(folder, project):
    """(repo, the project's root, its name, its entry `rating`, its schema file), or CannotRate."""
    top = kit_schema.git(folder, 'rev-parse', '--show-toplevel') if folder.is_dir() else None
    if top is None:
        raise CannotRate(f'{folder} is not in a git repository')
    repo = Path(top.rstrip('\r\n')).resolve()
    name, root, entry = project_of(repo, project)
    stamp, problem = kit_schema.read_stamp(root / kit_schema.SCHEMA_FILE)
    if problem is None and stamp.get('engine') not in kit_schema.ENGINES:
        problem = f'{kit_schema.SCHEMA_FILE} does not say its engine'
    if problem:
        raise CannotRate(f'{problem}. Build it with: python3 "{Path(__file__).resolve().with_name("schema_file.py")}" '
                         f'--repo "{repo}" --project "{name}"')
    return repo, root, name, entry, json.loads((root / kit_schema.SCHEMA_FILE).read_text(encoding='utf-8'))


def main(argv=None):
    """A crash is never a verdict: it exits 2."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        return _main(argv)
    except CannotRate as exc:
        print(f'cannot rate: {exc}', file=sys.stderr)
    except Exception as exc:
        print(f'cannot rate: {type(exc).__name__}: {exc}', file=sys.stderr)
    return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', type=Path, default=Path('.'))
    ap.add_argument('--project', metavar='NAME', help='needed where the manifest lists several')
    args = ap.parse_args(argv)
    repo, root, name, entry, schema = load(args.repo, args.project)
    print(report(name, schema, rate(schema, entry), kit_schema.behind(repo, root, name)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
