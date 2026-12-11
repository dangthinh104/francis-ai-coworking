# The club {#club}

A small club keeps the list of its members and its events: a visitor joins by giving a name, and the secretary accepts each new member, sees where every member stands and opens the club's events.

- Visitors, who join the club.
- The secretary, who accepts each new member, follows every member and opens events.

@answer scope="The whole club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=73e4f39f689de24f11559ed00bfce176e408f1ed

## Who does what? {#who}

@diagram workflow id=who-does-what title="Who does what" spec="{\"schema_version\": 2, \"diagram_type\": \"workflow\", \"meta\": {\"title\": \"Who does what\", \"output\": \"who-does-what.html\", \"locale\": \"en\"}, \"lanes\": [{\"id\": \"visitor\", \"label\": \"Visitor\"}, {\"id\": \"secretary\", \"label\": \"Secretary\"}], \"nodes\": [{\"id\": \"join\", \"lane\": \"visitor\", \"col\": 0, \"type\": \"frontend\", \"label\": \"Joins the club\", \"href\": \"members.html\"}, {\"id\": \"accept\", \"lane\": \"secretary\", \"col\": 1, \"type\": \"backend\", \"label\": \"Accepts a new member\", \"href\": \"members.html\"}, {\"id\": \"follow\", \"lane\": \"secretary\", \"col\": 2, \"type\": \"backend\", \"label\": \"Sees where a member stands\", \"href\": \"members.html\"}, {\"id\": \"open\", \"lane\": \"secretary\", \"col\": 3, \"type\": \"backend\", \"label\": \"Opens an event\", \"href\": \"events.html\"}], \"edges\": [{\"from\": \"join\", \"to\": \"accept\"}, {\"from\": \"accept\", \"to\": \"follow\"}]}"

## Where can you read more? {#pages}

The page on members tells how a visitor joins, which names the club accepts and where a member stands. The page on events tells how the secretary opens one. Point at a step of the diagram to open it.
