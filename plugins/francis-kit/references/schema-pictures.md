# The pictures of a schema: one per part, with the rating on it

`schema_draw.py` writes a candidate for archify for each picture that a plan names, from the schema file (`schema-file.md`) and its rating (`schema-rating.md`). It needs no Docker, no database and no archify.

```bash
python3 "<kit>/skills/map-project/scripts/schema_draw.py" --repo <git root> --project <name>
```

With `--check` it writes nothing and exits 1 where a picture is not what a run would write.

## The plan

`<root>/docs/diagrams/erd/pictures.yml`. A session writes it, and the owner may change it.

```yaml
language: vi                    # of the words the command adds: en (where left out) or vi
pictures:
  - name: orders                # the file is orders.json: small letters, digits, hyphens
    title: Đơn hàng
    groups:                     # each group is a column of the picture, its tables from top to bottom
      Khách: [customers, addresses]
      Đơn hàng: [orders, order_lines]
      Sản phẩm: [products]
links:                          # links that are meant, and that no foreign key declares
  - from: order_lines.sku
    to: products.sku
not_drawn:                      # tables left out on purpose
  - import_*
```

How to write one for a project that has none:

1. Run `schema_rating.py` first: its report names the tables that count and those that do not.
2. Take the parts from the project: its modules, or the capabilities of its specs. One picture for each, 7 to 14 tables and 20 lines at most. Past that archify lets lines share their way, and nobody can tell them apart; its gates do not see it, and the command says so. A picture of 25 tables could not be read at all.
3. Put a table in the group beside those it has most foreign keys to: long lines are the ones that run together. A table that many parts use, such as `users`, may stand in several pictures.
4. Write under `links` only what the code or the migrations show. A `C5?` on a picture is a guess: read the code before you write it there. Then the question mark goes. Write all the links of one kind, or a reader takes the table without one for unrelated.
5. Run the command. It names each table that no picture shows.

A table is named as in the entry `rating`: on PostgreSQL with its schema, unless that is `public`. One with a dot in its own name cannot be named. Views are not drawn.

## Looking at a picture

Render it into a new folder, and not into the repository: the HTML weighs about 1 MB and is not committed. Archify does not replace the evidence of an earlier run, so take a new folder each time.

```bash
node <archify>/bin/archify.mjs finalize erd <root>/docs/diagrams/erd/<name>.json <new folder>/<name>.html --quality standard --json
```

- Look at a screenshot before you show it. The gates do not see everything.
- Where archify refuses a picture, or lines crowd together, cut it in two, or move a group beside the one it has most lines to. Do not edit the JSON: the next run writes it again.
- For `vi` archify warns `i18n/locale-fallback`: its own buttons stay in English.

## Reading one

- `⚠ Q1×2 C3×1` beside a table: the rules with a finding there, and how many. The text below the picture says what each means.
- A solid line is a foreign key, a dashed one a link of the plan. A line joins two tables: the row it happens to touch means nothing. The badge FK marks the column.
- `→ teams` beside a type: the table the column points to, also where the picture does not show it. Where lines run together, or the ends of two lines meet between two tables and look like a link of their own, trust the arrow.
- `FK → teams`: a foreign key to a table outside the picture. A foreign key to the table itself carries the badge FK and `→` with the table's own name, and no line. An arrow with neither the word FK nor the badge FK is a link that no foreign key declares.
- It shows what the migrations build. Production may differ.
- A hypertable of TimescaleDB looks like any other table.

## After a change

When the schema file was built again, or `rating` or the plan changed, run the command and commit the JSON with it. These files are the one kind of diagram that carries no `sources`: they are made from the schema file, whose stamp says what it was built from, and `--check` takes the place of `cite_refs.py`.
