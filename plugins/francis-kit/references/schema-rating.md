# The rating of a schema: named rules, each with its source

`schema_rating.py` reads a project's schema file (`schema-file.md` tells how to build one) and prints what its rules find: query speed, consistency, good practice. It needs no Docker and no database, and it changes nothing. No finding blocks a pull request.

```bash
python3 "<kit>/skills/map-project/scripts/schema_rating.py" --repo <git root> --project <name>
```

## How to use a report

- A finding says what the schema is, not that it must change. Read the code that uses the table before proposing a migration.
- Counts are per rule. Never add them up or turn them into a grade: nobody can source a weight between the rules.
- **defect**: the data can go wrong. **risk**: it depends on data the file does not hold. **review**: often deliberate, a person decides. **candidate**: a guess, which a person confirms.
- A rule under "did not run" was not checked. Say so; it is not a zero.
- A rule "not yet measured" has been proven on made examples only. Look at its findings with more care.
- It speaks of what the migrations build. A table or an index made by hand in production is not in it.
- A domain of PostgreSQL hides its base type: money in a domain over `real`, or a time in one over `timestamp`, is not found.
- A column that points to another table under a name without `_id`, such as `symbol` or `created_by`, or with more words before it (`answered_by_member_id`), is not found by C5. An independent reading of thirty tables found no other kind of miss.
- A choice the project made on purpose is the person's to accept. Propose the item, with their reason; do not write it in their name.

## The rules

| id | axis | what it finds | engines | source | weight |
|---|---|---|---|---|---|
| Q1 | speed | a foreign key that no key or index covers: none over all rows has the key's columns, in any order, as its first ones | postgresql, sqlite | PostgreSQL manual 5.5.5; SQLite, Foreign Key Support, 3 | risk |
| Q2 | speed | a plain index whose columns begin another index over all rows, or are the same | all | SchemaCrawler, LinterRedundantIndexes | review |
| C1 | consistency | a foreign key whose type differs from that of the column it points to. Length and precision are not compared | postgresql, sqlite | SchemaCrawler, LinterForeignKeyMismatch | defect |
| C2 | consistency | a unique key of several columns, one of them nullable: rows with NULL there are never duplicates | all | SchemaCrawler, LinterNullColumnsInIndex | review |
| C3 | consistency | a `timestamp` with no time zone, at any precision | postgresql | PostgreSQL wiki, Don't Do This | risk |
| C4 | consistency | a unique key on a table with `deleted_at` that counts deleted rows, so a deleted one blocks a new one | all | kit rule | review |
| C5 | consistency | a column `x_id` with no foreign key that seems to point to another table | all | Karwin, SQL Antipatterns, Keyless Entry | candidate |
| C6 | consistency | a table with no primary key | all | SchemaCrawler, LinterTableWithNoPrimaryKey | defect |
| C7 | consistency | a table on a storage engine that keeps no foreign key: MyISAM, Aria, MEMORY, CSV, ARCHIVE | mysql, mariadb | MySQL manual, FOREIGN KEY Constraints; MariaDB, Foreign Keys | risk |
| B1 | practice | a pair `x_type` and `x_id` that can point to any table | all | Karwin, SQL Antipatterns, Polymorphic Associations | review |
| B2 | practice | columns of one type with one name and numbers that follow (`phone1`, `phone2`; `phone`, `phone_2`) | all | Karwin, SQL Antipatterns, Multicolumn Attributes | review |
| B3 | practice | `serial` in place of an identity column | postgresql | PostgreSQL wiki, Don't Do This | review |
| B4 | practice | money in a type that rounds: a column under `money`, or one with amount, price, cost, fee, salary or revenue in its name. On SQLite `decimal` rounds too | all | Karwin, SQL Antipatterns, Rounding Errors | defect |
| B5 | practice | text in `utf8mb3`, which holds no character of four bytes | mysql, mariadb | MySQL manual, The utf8mb3 Character Set | risk |

The right form for C4: `UNIQUE (slug) WHERE deleted_at IS NULL` on PostgreSQL and SQLite; on MySQL and MariaDB a generated column that is NULL for deleted rows, in the key beside `slug`. A key on `slug` and `deleted_at` is not it: two live rows both have NULL there.

## The entry

Beside `schema` in `.claude/kit.yml`. It is optional, and so is each part. Changing it does not make the schema file stale.

```yaml
rating:
  framework: laravel            # its own tables are not rated; what it writes by itself is one note
  leave_out:                    # tables not to rate, such as the children of a partitioned table
    - prices_2026_*
  money:                        # columns that hold money under another name
    - orders.total
  accepted:
    - rule: C3
      why: every time is kept in UTC, and CLAUDE.md says so
      by: Ann
      date: 2026-12-14
    - rule: C2
      on: [attendances.guest_id]
      why: a member has no guest, and the code refuses two
      by: Ann
      date: 2026-12-14
```

- Without `on` a rule is accepted for the whole project, the next finding of it too.
- A pattern is `table` or `table.column`; `*` stands for any characters but a dot. On PostgreSQL write the schema before the table unless it is `public`.
- A pattern of a table covers each finding of the rule in it. Patterns of columns cover a finding only when they name each of its columns, as the report lists them.
- A pattern or an acceptance that covers nothing is named at the end of the report: correct or remove it.
