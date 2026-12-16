# The findings read by someone else (045/SC-003)

Read on 2026-12-14 by a session that did not write the rules, on the schemas of five projects built from their migrations on their own engines: two on Laravel and PostgreSQL, two on plain SQL and PostgreSQL, one on Laravel and MySQL. All findings of a rule on an engine, or 20 drawn at random. A finding nobody could settle counts as not true. The rules were corrected after that reading, and the same 113 findings came out.

| rule | engine | found | judged | true |
|---|---|---|---|---|
| Q1 | postgresql | 76 | 20 | 20 |
| Q2 | postgresql | 18 | 18 | 18 |
| C2 | postgresql | 3 | 3 | 3 |
| C2 | mysql | 1 | 1 | 1 |
| C3 | postgresql | 216 | 20 | 20 |
| C4 | postgresql | 3 | 3 | 3 |
| C4 | mysql | 1 | 1 | 1 |
| C5 | postgresql | 10 | 10 | 9 |
| C6 | postgresql | 5 | 5 | 5 |
| B1 | postgresql | 1 | 1 | 1 |
| B2 | postgresql | 11 | 11 | 11 |
| B3 | postgresql | 40 | 20 | 20 |

C1, C7, B4 and B5 found nothing in these projects. No project on MariaDB or SQLite was at hand.

The same session read thirty tables by hand for what the rules miss. All it found is of C5: columns that point to another table under a name that does not say so (`symbol`, `created_by`, `answered_by_member_profile_id`).
