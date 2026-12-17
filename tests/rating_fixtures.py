"""The made schemas of spec 045: for each engine, tables with a fault planted and tables with the right form.

`python tests/rating_fixtures.py` builds them on real databases in Docker with the kit's own command and
writes tests/fixtures/rating/<name>.json, which the tests read without Docker. Run it again after a change
here or of the reader's version. FOUND says what the rating must give of each, no more and no less.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'rating'
COMMAND = HERE.parent / 'plugins' / 'francis-kit' / 'skills' / 'map-project' / 'scripts' / 'schema_file.py'
ID = 'id int generated always as identity primary key'

POSTGRESQL = f'''
create table shops({ID});
create table pairs(a int, b int, primary key (a, b));
create table clients({ID}, client_id varchar(20) not null unique);

create table q1_none({ID}, shop_id int references shops(id));
create table q1_deleted({ID}, shop_id int references shops(id), deleted_at timestamptz);
create index on q1_deleted(shop_id) where deleted_at is null;
create table q1_expression({ID}, shop_id int references shops(id), note text);
create index on q1_expression(lower(note), shop_id);
create table q1_ok_order({ID}, a int, b int, note text, foreign key (a, b) references pairs(a, b));
create index on q1_ok_order(b, a, note);
create table q1_ok_not_null({ID}, shop_id int references shops(id));
create index on q1_ok_not_null(shop_id) where shop_id is not null;

create table q2_begins({ID}, a int not null, b int not null);
create index q2_begins_short on q2_begins(a); create index q2_begins_long on q2_begins(a, b);
create table q2_unique({ID}, a int not null, b int not null, unique (a, b));
create index q2_unique_short on q2_unique(a);
create table q2_twins({ID}, a int);
create index q2_twins_one on q2_twins(a); create index q2_twins_two on q2_twins(a);
create table q2_ok({ID}, a int not null, b int not null, c int, tags int[], word text, unique (b, a));
create index on q2_ok(a desc); create index on q2_ok(a, c); create index on q2_ok using gin (tags);
create index on q2_ok(tags, c); create index on q2_ok(b) where c > 0; create index on q2_ok(c) include (a);
create index on q2_ok(c, b); create index on q2_ok(word text_pattern_ops); create index on q2_ok(word, b);

create table c1_wider({ID}, shop_id bigint references shops(id)); create index on c1_wider(shop_id);
create table c1_ok_length({ID}, client_id varchar(90) references clients(client_id)); create index on c1_ok_length(client_id);

create table c2_null({ID}, a int not null, b int, unique (a, b));
create table c2_ok_distinct({ID}, a int not null, b int, unique nulls not distinct (a, b));
create table c2_ok_where({ID}, a int not null, b int);
create unique index on c2_ok_where(a, b) where b is not null;
create table c2_ok_expression({ID}, a int not null, b int);
create unique index on c2_ok_expression(a, coalesce(b, 0));
create table c2_ok_single({ID}, a int unique);

create table c3_times({ID}, starts_at timestamp, ends_at timestamp(3), ok_at timestamptz, opens time);

create table c4_counts({ID}, slug text not null unique, deleted_at timestamptz);
create table c4_ok_where({ID}, slug text not null, deleted_at timestamptz);
create unique index on c4_ok_where(slug) where deleted_at is null;
create table c4_ok_expression({ID}, slug text not null, deleted_at timestamptz);
create unique index on c4_ok_expression(slug, coalesce(deleted_at, 'epoch'::timestamptz));
create table c4_left_to_c2({ID}, slug text not null, deleted_at timestamptz, unique (slug, deleted_at));

create table c5_same_name({ID}, client_id varchar(64));
create table c5_by_table({ID}, shop_id int);
create table c5_ok_type({ID}, shop_id text, remote_id text);
create table c5_ok_signal(signal_id int primary key);
create table c5_ok_signal_too(signal_id int primary key);

create table c6_keyless(a int);

create table b1_pair({ID}, shop_type text, shop_id int);
create table b1_ok({ID}, shop_type text, shop_id int references shops(id)); create index on b1_ok(shop_id);

create table b2_numbers({ID}, phone1 text, phone2 text, line text, line_2 text);
create table b2_ok({ID}, sha1 text, sha256 text, part1 text, part2 int);

create table b3_serial(id bigserial primary key);

create table b4_money({ID}, price real, unit_cost double precision, total double precision);
create table b4_ok({ID}, price numeric(10, 2), feedback real, total double precision);

create schema elsewhere; create table elsewhere.shops(id int primary key);
create table q1_elsewhere({ID}, shop_type text, shop_id int references elsewhere.shops(id));
create table q1_ok_quoted({ID}, "shop id" int references shops(id));
create index on q1_ok_quoted("shop id") where "shop id" is not null;
create table q2_twins_filled({ID}, a int);
create index q2_filled_one on q2_twins_filled(a); create index q2_filled_two on q2_twins_filled(a) with (fillfactor = 70);
create table q2_ok_exclusion({ID}, room int, a int, constraint q2_one_room exclude using btree (room with =));
create index on q2_ok_exclusion(room, a);
create table "q2_ok (odd)"({ID}, tags int[], a int);
create index on "q2_ok (odd)" using gin (tags); create index on "q2_ok (odd)"(tags, a);
create table c1_two({ID}, a bigint, b bigint, foreign key (a, b) references pairs(a, b)); create index on c1_two(a, b);
create domain whole as int;
create table c1_ok_domain({ID}, shop_id whole references shops(id)); create index on c1_ok_domain(shop_id);
create table c2_or({ID}, a int not null, b int, k int not null);
create unique index on c2_or(a, b) where b > 0 or k = 1;
create table c2_ok_compared({ID}, a int not null, status varchar(9), "b c" int, k int not null);
create unique index on c2_ok_compared(a, status) where status = 'active';
create unique index on c2_ok_compared(a, "b c") where "b c" is not null and (k = 1 or k = 2);
create table c4_lowered({ID}, tenant int not null, email text not null, deleted_at timestamptz);
create unique index on c4_lowered(tenant, lower(email));
create extension postgres_fdw; create server far foreign data wrapper postgres_fdw;
create foreign table c6_ok_foreign(a int) server far;
create sequence shared;
create table b3_ok_one({ID}, n int default nextval('shared')); create table b3_ok_two({ID}, n int default nextval('shared'));

create view seen as select price from b4_money;
'''

LARAVEL = '''
create table users(id bigserial primary key, email_verified_at timestamp(0), created_at timestamp(0), updated_at timestamp(0));
create table events(id bigserial primary key, number serial, starts_at timestamp(0), created_at timestamp(0),
  deleted_at timestamp(0));
create table sessions(id varchar(255) primary key, created_at timestamp(0));
create table old_2025(a int);
create view seen as select starts_at from events;
'''

# For the pictures of 046.
DRAWING = '''
create table teams(id bigserial primary key, created_at timestamp(0));
create table pairs(a int, b int, primary key (a, b));
create table people(id int primary key, team_id bigint not null references teams(id), boss_id int references people(id),
  a int, b int, email text not null unique, foreign key (a, b) references pairs(a, b));
create index on people(team_id); create index on people(boss_id); create index on people(a, b);
create table badges(id int primary key, person_id int not null unique references people(id));
create schema elsewhere; create table elsewhere.places(id int primary key);
create table notes(person_id int, badge_id int, place_id int references elsewhere.places(id), starts_at timestamp, ends_at timestamp);
create table old(id int primary key);
create table ends(a int not null, b int not null unique references teams(id), c int references teams(id) unique, d int, e int,
  f int references teams(id), g int references teams(id), "x.y" int references teams(id), primary key (a, b),
  foreign key (b) references teams(id), foreign key (d, e) references pairs(a, b), unique (a, f), at timestamptz,
  unique (d));
create unique index on ends(f) where a > 0;
create table kinds(id int primary key, team_id bigint, person_id int, code text);
create table spare(id int primary key);
create view seen as select starts_at from notes;
'''

KEY = 'id int auto_increment primary key'
MYSQL = f'''
create table shops({KEY});
create table clients({KEY}, client_id varchar(20) not null unique);
create table q1_is_the_engines({KEY}, shop_id int, foreign key (shop_id) references shops(id));

create table q2_begins({KEY}, a int not null, b int not null, key short (a), key lengthy (a, b));
create table q2_unique({KEY}, a int not null, b int not null, key short (a), unique key lengthy (a, b));
create table q2_twins({KEY}, a int, key one (a), key two (a));
create table q2_ok({KEY}, a int, b int, name varchar(90), word text,
  key falling (a desc), key rising (a, b), key part (name(10)), key whole (name, b), fulltext key text_one (name),
  fulltext key text_two (name, word));

create table c2_null({KEY}, a int not null, b int, unique key two (a, b));
create table c2_ok({KEY}, a int not null, b int not null, unique key two (a, b));

create table c4_counts({KEY}, slug varchar(20) not null, deleted_at datetime, unique key own (slug));
create table c4_ok_generated({KEY}, slug varchar(20) not null, deleted_at datetime,
  active int generated always as (if(deleted_at is null, 1, null)) stored, unique key own (slug, active));
create table c4_left_to_c2({KEY}, slug varchar(20) not null, deleted_at datetime, unique key own (slug, deleted_at));

create table c5_same_name({KEY}, client_id varchar(64));
create table c5_by_table({KEY}, shop_id int);
create table c5_ok({KEY}, shop_id int unsigned);

create table c6_keyless(a int);
create table c7_myisam({KEY}) engine=MyISAM;
create table c7_memory({KEY}, a int, b int, key short (a), key lengthy (a, b)) engine=MEMORY;
create table q2_twins_noted({KEY}, a int, key one (a), key two (a) comment 'the other');

create table b1_pair({KEY}, shop_type varchar(20), shop_id int);
create table b1_ok({KEY}, shop_type varchar(20), shop_id int, foreign key (shop_id) references shops(id));
create table b2_numbers({KEY}, phone1 varchar(9), phone2 varchar(9), line varchar(9), line_2 varchar(9));
create table b2_ok({KEY}, sha1 varchar(9), sha256 varchar(9), part1 varchar(9), part2 int);
create table b4_money({KEY}, price float, unit_cost double, total double);
create table b4_ok({KEY}, price decimal(10, 2), feedback float, total double);
create table b5_table({KEY}, name varchar(9), kind enum('a'), other varchar(9) character set utf8mb4, number int) default charset=utf8mb3;
create table b5_ok({KEY}, name varchar(9)) default charset=utf8mb4 comment='once  CHARSET=utf8mb3';
create table b5_column({KEY}, name varchar(9), old varchar(9) character set utf8mb3);

create view seen as select price from b4_money;
'''
# MariaDB has no index on an expression.
MYSQL_ONLY = f'''
create table c4_ok_expression({KEY}, slug varchar(20) not null, deleted_at datetime,
  unique key own (slug, (coalesce(deleted_at, '1970-01-01'))));
create table q2_ok_expression({KEY}, name varchar(90), b int, key lowered ((lower(name))), key more ((lower(name)), b));
create table q2_ok_parser({KEY}, name varchar(90), a int, b int, fulltext key one (name), fulltext key two (name) with parser ngram,
  key short (a), key lengthy (a, b) invisible);
'''
MARIADB_ONLY = f'''
create table c2_versioned({KEY}, slug varchar(20) not null, a int not null, b int, deleted_at datetime,
  unique key own (slug), unique key two (a, b)) with system versioning;
'''

ROW = 'id integer primary key'
SQLITE = f'''
create table shops({ROW});
create table clients({ROW}, client_id varchar(20) not null unique);
create table q1_none({ROW}, shop_id integer references shops(id));
create table q1_ok_is_the_key(id integer primary key references shops(id));
create table q1_ok({ROW}, shop_id integer references shops(id)); create index q1_ok_one on q1_ok(shop_id);
create table q2_begins({ROW}, a int not null, b int not null);
create index q2_begins_short on q2_begins(a); create index q2_begins_long on q2_begins(a, b);
create table q2_ok({ROW}, a text, b int);
create index q2_ok_nocase on q2_ok(a collate nocase); create index q2_ok_long on q2_ok(a, b);
create index q2_ok_part on q2_ok(b) where a is not null; create index q2_ok_b on q2_ok(b, a);
create table c1_text({ROW}, shop_id text references shops(id)); create index c1_text_one on c1_text(shop_id);
create table c1_ok({ROW}, shop_id bigint references shops(id)); create index c1_ok_one on c1_ok(shop_id);
create table c2_null({ROW}, a int not null, b int, unique (a, b));
create table c2_ok_where({ROW}, a int not null, b int);
create unique index c2_ok_where_one on c2_ok_where(a, b) where b is not null;
create table c4_counts({ROW}, slug text not null unique, deleted_at text);
create table c4_ok_where({ROW}, slug text not null, deleted_at text);
create unique index c4_ok_where_one on c4_ok_where(slug) where deleted_at is null;
create table c4_ok_generated({ROW}, slug text not null, deleted_at text,
  active int generated always as (case when deleted_at is null then 1 end) stored, unique (slug, active));
create table c5_same_name({ROW}, client_id varchar(64));
create table c5_by_table({ROW}, shop_id integer);
create table c5_ok({ROW}, shop_id text);
create table c6_keyless(a int);
create virtual table c6_ok_virtual using fts5(body);
create table b1_pair({ROW}, shop_type text, shop_id integer);
create table b1_ok({ROW}, shop_type text, shop_id integer references shops(id)); create index b1_ok_one on b1_ok(shop_id);
create table b2_numbers({ROW}, phone1 text, phone2 text);
create table b2_ok({ROW}, sha1 text, sha256 text);
create table b4_money({ROW}, price decimal(10, 2), unit_cost real, total real);
create table b4_ok({ROW}, price integer, fee text, feedback real, price_date date, total real);
create table q1_ok_case({ROW}, shop_id integer references shops(id)); create index q1_ok_case_one on q1_ok_case(Shop_Id);
create table q1_ok_comment({ROW}, shop_id integer references shops(id), b int);
create index q1_ok_comment_one on q1_ok_comment(shop_id /* the shop, first */, b);
create table q1_ok_quoted({ROW}, "shop id" integer references shops(id), shop_two integer references shops(id));
create index q1_ok_quoted_one on q1_ok_quoted("shop id") where "shop id" is not null;
create index q1_ok_quoted_two on q1_ok_quoted(shop_two) where shop_two notnull;
create table c1_untyped({ROW}, shop_id references shops(id)); create index c1_untyped_one on c1_untyped(shop_id);
create table odd_one("my id" text not null, primary key ("my id"));
create table q1_ok_spaced({ROW}, "odd id" text not null unique references odd_one("my id"));
create table c4_ok_commented({ROW}, deleted_at text, slug text not null, -- shown in the address, it's long
  active int generated always as (case when deleted_at is null then 1 end) stored, unique (slug, active));
create view seen as select price from b4_money;
'''

# (rule, table, columns) the rating gives with `money: [b4_money.total]`, on every engine.
EVERY = {
    ('C2', 'c2_null', 'b'), ('C4', 'c4_counts', 'slug'), ('C5', 'c5_same_name', 'client_id'),
    ('C5', 'c5_by_table', 'shop_id'), ('C6', 'c6_keyless', ''), ('B1', 'b1_pair', 'shop_type shop_id'),
    ('B2', 'b2_numbers', 'phone1 phone2'), ('B4', 'b4_money', 'price'), ('B4', 'b4_money', 'unit_cost'),
    ('B4', 'b4_money', 'total'), ('Q2', 'q2_begins', 'a')}
OF_MYSQL = EVERY | {
    ('Q2', 'q2_unique', 'a'), ('Q2', 'q2_twins', 'a'), ('C2', 'c4_left_to_c2', 'deleted_at'), ('C7', 'c7_myisam', ''),
    ('C7', 'c7_memory', ''), ('Q2', 'q2_twins_noted', 'a'), ('B2', 'b2_numbers', 'line line_2'), ('B5', 'b5_table', 'name kind'), ('B5', 'b5_column', 'old')}
FOUND = {
    'postgresql': EVERY | {
        ('Q1', 'q1_none', 'shop_id'), ('Q1', 'q1_deleted', 'shop_id'), ('Q1', 'q1_expression', 'shop_id'),
        ('Q2', 'q2_unique', 'a'), ('Q2', 'q2_twins', 'a'), ('C1', 'c1_wider', 'shop_id'),
        ('C2', 'c4_left_to_c2', 'deleted_at'), ('C3', 'c3_times', 'starts_at'), ('C3', 'c3_times', 'ends_at'),
        ('B2', 'b2_numbers', 'line line_2'), ('B3', 'b3_serial', 'id'),
        ('Q1', 'q1_elsewhere', 'shop_id'), ('Q2', 'q2_twins_filled', 'a'), ('C1', 'c1_two', 'a b'), ('C2', 'c2_or', 'b'),
        ('C4', 'c4_lowered', 'tenant email')},
    'mysql': OF_MYSQL,
    'mariadb': OF_MYSQL | {('C2', 'c2_versioned', 'b'), ('C4', 'c2_versioned', 'slug'), ('C4', 'c2_versioned', 'a b')},
    'sqlite': EVERY | {('Q1', 'q1_none', 'shop_id'), ('C1', 'c1_text', 'shop_id'), ('C1', 'c1_untyped', 'shop_id')},
}
# The right form that stands beside the fault of each rule: tables that begin so, or one column.
RIGHT = {'Q1': 'q1_ok', 'Q2': 'q2_ok', 'C1': 'c1_ok', 'C2': 'c2_ok', 'C3': 'c3_times.ok_at', 'C4': 'c4_ok', 'C5': 'c5_ok',
         'C6': 'shops', 'C7': 'shops', 'B1': 'b1_ok', 'B2': 'b2_ok', 'B3': 'shops.id', 'B4': 'b4_ok', 'B5': 'b5_ok'}



def tenant(key):
    """For the tenant of 047, the same on every engine: `shops` holds the tenants, `apart` is under `without`."""
    return f'''
create table shops({key});
create table held({key}, note text);
create table apart({key}, shop_id int);
create table customers({key}, shop_id int not null, number varchar(20) not null, unique (shop_id, number),
  unique (shop_id, id));
create table labels({key}, shop_id int not null, email varchar(90) not null unique);
create index labels_shop on labels(shop_id);
create table loose({key}, shop_id int);
create index loose_shop on loose(shop_id);
create table calls({key}, shop_id int not null, customer_id int, parent_id int,
  foreign key (customer_id) references customers(id), foreign key (parent_id) references calls(id));
create index calls_shop on calls(shop_id, customer_id);
create table visits({key}, shop_id int not null, customer_id int not null,
  foreign key (shop_id, customer_id) references customers(shop_id, id));
create index visits_shop on visits(shop_id, customer_id);
create table unindexed({key}, shop_id int not null, note varchar(20));
create index unindexed_note on unindexed(note, shop_id);
'''


# (rule, table, columns) the tenant check gives on each engine, with TENANT_ENTRY.
TENANT_ENTRY = {'column': 'shop_id', 'table': 'shops', 'without': [{'on': 'apart', 'why': 'a log kept apart'}]}
TENANT_FOUND = {('T1', 'held', ''), ('T1', 'loose', 'shop_id'), ('T2', 'calls', 'customer_id'),
                ('T2', 'calls', 'parent_id'), ('T3', 'unindexed', 'shop_id'), ('T4', 'labels', 'email')}

PSQL = 'psql -v ON_ERROR_STOP=1 -q -f all.sql'
CLIENT = '{} -h "$MYSQL_HOST" -u "$MYSQL_USER" "$MYSQL_DATABASE" < all.sql'
PYTHON = ("python -c \"import os, sqlite3; d = sqlite3.connect(os.environ['SQLITE_DATABASE']); "
          "d.executescript(open('all.sql').read()); d.commit()\"")
MADE = {
    'postgresql': ('postgresql', 'postgres:17', 'postgres:17', PSQL, POSTGRESQL),
    'laravel': ('postgresql', 'postgres:17', 'postgres:17', PSQL, LARAVEL),
    'drawing': ('postgresql', 'postgres:17', 'postgres:17', PSQL, DRAWING),
    'mysql': ('mysql', 'mysql:8.0', 'mysql:8.0', CLIENT.format('mysql'), MYSQL + MYSQL_ONLY),
    'mariadb': ('mariadb', 'mariadb:11', 'mariadb:11', CLIENT.format('mariadb'), MYSQL + MARIADB_ONLY),
    'sqlite': ('sqlite', None, 'python:3.13-slim', PYTHON, SQLITE),
    'tenant_postgresql': ('postgresql', 'postgres:17', 'postgres:17', PSQL, tenant(ID)),
    'tenant_mysql': ('mysql', 'mysql:8.0', 'mysql:8.0', CLIENT.format('mysql'), tenant(KEY)),
    'tenant_mariadb': ('mariadb', 'mariadb:11', 'mariadb:11', CLIENT.format('mariadb'), tenant(KEY)),
    'tenant_sqlite': ('sqlite', None, 'python:3.13-slim', PYTHON, tenant(ROW)),
}


def build(name):
    engine, image, runner, migrate, sql = MADE[name]
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder)
        entry = {'engine': engine, 'runner': runner, 'migrate': migrate, 'migrations': ['all.sql'],
                 **({'image': image} if image else {})}
        (repo / '.claude').mkdir()
        (repo / '.claude' / 'kit.yml').write_bytes(json.dumps(
            {'version': 2, 'projects': [{'name': 'demo', 'root': '.', 'schema': entry}]}).encode())
        (repo / 'all.sql').write_bytes(sql.encode())
        for args in (['init', '-q'], ['add', '-A'],
                     ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'made']):
            subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=repo, check=True)
        subprocess.run([sys.executable, str(COMMAND), '--repo', folder], check=True)
        made = json.loads((repo / 'docs' / 'diagrams' / 'schema.json').read_text(encoding='utf-8'))
    made['stamp']['commit'] = '0' * 40
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f'{name}.json').write_bytes((json.dumps(made, ensure_ascii=False, indent=1) + '\n').encode())


if __name__ == '__main__':
    for each in sys.argv[1:] or MADE:
        build(each)
