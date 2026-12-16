# The schema file: a project's database, built from its migrations

`docs/diagrams/schema.json` holds the tables, views, columns, keys and indexes of a project's database (PostgreSQL, MySQL, MariaDB or SQLite), as the migrations build them, and says which commit and which images it was built from. It is for the people and sessions who write the project's code. It holds no data.

```bash
python3 "<kit>/skills/map-project/scripts/schema_file.py" --repo <git root> --project <name>
```

The command reads everything as `HEAD` holds it: commit the entry and the migrations first. It needs Docker, and it never connects to a real database: the migrations run in a container that can reach an empty temporary database and nothing else, not the internet either. It removes what it created. Commit the file it writes.

The doctor says `STALE S22` (the schema file) when the entry or a migration has changed since. It is a note and fails nothing: run the command again.

## The entry

In `.claude/kit.yml`, under the project:

| Part | What it is |
|---|---|
| `engine` | `postgresql`, `mysql`, `mariadb` or `sqlite`: the one production runs, where the tests or the development machines run on another |
| `image` | The database, at the version production runs: the tag its compose file or CI names, never `latest`. SQLite has no server and takes no `image` |
| `runner` | An image that holds what the migrations need to run. It must be on the machine or fetchable: the command builds no image. Nothing can be downloaded while `migrate` runs |
| `migrate` | One command, run with `sh` from the project's root in a writable copy of the commit. The copy holds no ignored file: no `.env`, no `vendor/`, no `node_modules/` |
| `migrations` | Patterns of the migration files, from the project's root. `*` stays in one directory, `**` crosses them |
| `schemas` | PostgreSQL only: the database schemas to read. Leave it out for `public` |

`migrate` finds the temporary database in these variables, and sees no other variable of yours:

| Engine | Variables |
|---|---|
| `postgresql` | `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`. `psql` reads them by itself |
| `mysql`, `mariadb` | `MYSQL_HOST`, `MYSQL_TCP_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PWD`. Give the client the user and the database yourself |
| `sqlite` | `SQLITE_DATABASE`, the path of an empty file. Migrations that write to another file leave nothing to read, and the run fails |

**`migrate` must stop at the first error** and exit with a status other than 0. One that goes on leaves half a schema, whose counts look complete.

**Never take code from `runner` that the commit has too.** The image often holds an older copy of the application. Copy its packages into the copy of the commit; do not link them, and do not change into the image's own directory.

Pin a kit release that knows the entry before adding it: the doctor of an older one reports an unknown key.

### Laravel on PostgreSQL

`runner` is the project's development image. Laravel wants some `APP_KEY`; any value does, so do not put a real one here.

```yaml
schema:
  engine: postgresql
  image: postgres:17
  runner: my-app-dev
  migrate: >-
    cp -r /var/www/html/vendor . &&
    APP_KEY=base64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
    DB_CONNECTION=pgsql DB_HOST=$PGHOST DB_PORT=$PGPORT DB_DATABASE=$PGDATABASE
    DB_USERNAME=$PGUSER DB_PASSWORD=$PGPASSWORD php artisan migrate --force
  migrations:
    - database/migrations/**
```

### Laravel on MySQL

On MariaDB change `engine`, the `image` (`mariadb:11`) and, from Laravel 11 on, `DB_CONNECTION=mariadb`.

```yaml
schema:
  engine: mysql
  image: mysql:8.0
  runner: my-app-dev
  migrate: >-
    cp -r /var/www/html/vendor . &&
    APP_KEY=base64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
    DB_CONNECTION=mysql DB_HOST=$MYSQL_HOST DB_PORT=$MYSQL_TCP_PORT DB_DATABASE=$MYSQL_DATABASE
    DB_USERNAME=$MYSQL_USER DB_PASSWORD=$MYSQL_PWD php artisan migrate --force
  migrations:
    - database/migrations/**
```

### Laravel on SQLite

```yaml
schema:
  engine: sqlite
  runner: my-app-dev
  migrate: >-
    cp -r /var/www/html/vendor . &&
    APP_KEY=base64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
    DB_CONNECTION=sqlite DB_DATABASE=$SQLITE_DATABASE php artisan migrate --force
  migrations:
    - database/migrations/**
```

### Plain SQL on PostgreSQL

The database's own image has `psql`, so it is the `runner` too. The shell gives the files in the order of their names.

```yaml
schema:
  engine: postgresql
  image: postgres:17
  runner: postgres:17
  migrate: for f in migrations/*.sql; do psql -v ON_ERROR_STOP=1 -q -f "$f" || exit 1; done
  migrations:
    - migrations/*.sql
```

### Plain SQL on MariaDB

On MySQL the client is `mysql --default-character-set=utf8mb4`: without that the client of the official image spoils every letter that is not ASCII, and says nothing. Both clients stop at the first error when they read a file.

```yaml
schema:
  engine: mariadb
  image: mariadb:11
  runner: mariadb:11
  migrate: >-
    for f in migrations/*.sql; do
    mariadb -h "$MYSQL_HOST" -u "$MYSQL_USER" "$MYSQL_DATABASE" < "$f" || exit 1; done
  migrations:
    - migrations/*.sql
```

## Reading the file

- The stamp names the engine. What follows holds on every one unless it says otherwise.
- On MySQL and MariaDB read an index from the `def` of its table: its own loses the direction, the length of a prefix and the expressions among its columns. The storage engine and the character set are there too. A `SYSTEM VERSIONED` table of MariaDB comes without a `def`.
- On MariaDB a column without a default has the default `NULL` as text, and a text default keeps its quotes.
- On SQLite a generated column is missing from `columns`; the `def` of the table has it, and the word `STRICT`. The reader fails on a foreign key that does not name the column it points to: write `references parent(id)`, not `references parent`. It fails too where the capitals of that table or column differ from those it was made with, or where the table has a space in its name.
- On PostgreSQL read an index from its `def`, not from its `columns`: for `lower(email)` the list says `lower`.
- On PostgreSQL an identity column carries no mark. A `serial` column shows `nextval(...)` as its default.
- A table a framework made for itself is there like any other.
- What production has outside its migrations is not there.
