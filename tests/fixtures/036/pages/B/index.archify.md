# The club {#club}

A small club keeps the list of its members: a visitor joins by giving a name, and the secretary accepts each new member and sees where every member stands.

- Visitors, who join the club.
- The secretary, who accepts each new member and follows every member.

@answer scope="The whole club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=62d71b94b58783cab717b2eb4e27a5b6bfdff92d

## Who does what? {#who}

@diagram workflow id=who-does-what title="Who does what" spec="{\"schema_version\": 2, \"diagram_type\": \"workflow\", \"meta\": {\"title\": \"Who does what\", \"output\": \"who-does-what.html\", \"locale\": \"en\"}, \"lanes\": [{\"id\": \"visitor\", \"label\": \"Visitor\"}, {\"id\": \"secretary\", \"label\": \"Secretary\"}], \"nodes\": [{\"id\": \"join\", \"lane\": \"visitor\", \"col\": 0, \"type\": \"frontend\", \"label\": \"Joins the club\", \"href\": \"members.html\"}, {\"id\": \"accept\", \"lane\": \"secretary\", \"col\": 1, \"type\": \"backend\", \"label\": \"Accepts a new member\", \"href\": \"members.html\"}, {\"id\": \"follow\", \"lane\": \"secretary\", \"col\": 2, \"type\": \"backend\", \"label\": \"Sees where a member stands\", \"href\": \"members.html\"}], \"edges\": [{\"from\": \"join\", \"to\": \"accept\"}, {\"from\": \"accept\", \"to\": \"follow\"}]}"

## Where can you read more? {#pages}

The page on members tells how a visitor joins, which names the club accepts and where a member stands. Point at a step of the diagram to open it.
