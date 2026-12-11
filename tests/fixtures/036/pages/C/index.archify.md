# The club {#club}

A small club keeps the list of its members: a visitor joins by giving a name, and the secretary keeps the club's Alphas, Betas, Gammas and Deltas.

- Visitors, who join the club.
- The secretary, who keeps the club's records.

@answer scope="The whole club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=bafe5ab5110cfa5c839ee747e2fad5808686ed28

## Who does what? {#who}

@diagram workflow id=who-does-what title="Who does what" spec="{\"schema_version\": 2, \"diagram_type\": \"workflow\", \"meta\": {\"title\": \"Who does what\", \"output\": \"who-does-what.html\", \"locale\": \"en\"}, \"lanes\": [{\"id\": \"visitor\", \"label\": \"Visitor\"}, {\"id\": \"secretary\", \"label\": \"Secretary\"}], \"nodes\": [{\"id\": \"join\", \"lane\": \"visitor\", \"col\": 0, \"type\": \"frontend\", \"label\": \"Joins the club\", \"href\": \"members.html\"}, {\"id\": \"keep\", \"lane\": \"secretary\", \"col\": 1, \"type\": \"backend\", \"label\": \"Keeps the club's records\", \"href\": \"members.html\"}], \"edges\": [{\"from\": \"join\", \"to\": \"keep\"}]}"

## Where can you read more? {#pages}

The page on members tells how a visitor joins and where each of the club's records stands. Point at a step of the diagram to open it.
