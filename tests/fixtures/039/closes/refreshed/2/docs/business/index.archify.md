# The club {#club}

A small club keeps the list of its members: a visitor joins by giving a name, the secretary accepts each new member and sees where every member stands, and a member may leave the club.

- Visitors, who join the club.
- The secretary, who accepts each new member and follows every member.
- Members, who may leave the club.

@answer scope="The whole club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=e18f8ee1b7fbc698323e6a35677681d37087c563

## Who does what? {#who}

@diagram workflow id=who-does-what title="Who does what" spec="{\"schema_version\": 2, \"diagram_type\": \"workflow\", \"meta\": {\"title\": \"Who does what\", \"output\": \"who-does-what.html\", \"locale\": \"en\"}, \"lanes\": [{\"id\": \"visitor\", \"label\": \"Visitor\"}, {\"id\": \"secretary\", \"label\": \"Secretary\"}, {\"id\": \"member\", \"label\": \"Member\"}], \"nodes\": [{\"id\": \"join\", \"lane\": \"visitor\", \"col\": 0, \"type\": \"frontend\", \"label\": \"Joins the club\", \"href\": \"members.html\"}, {\"id\": \"accept\", \"lane\": \"secretary\", \"col\": 1, \"type\": \"backend\", \"label\": \"Accepts a new member\", \"href\": \"members.html\"}, {\"id\": \"follow\", \"lane\": \"secretary\", \"col\": 2, \"type\": \"backend\", \"label\": \"Sees where a member stands\", \"href\": \"members.html\"}, {\"id\": \"leave\", \"lane\": \"member\", \"col\": 3, \"type\": \"frontend\", \"label\": \"Leaves the club\", \"href\": \"members.html\"}], \"edges\": [{\"from\": \"join\", \"to\": \"accept\"}, {\"from\": \"accept\", \"to\": \"follow\"}]}"

## Where can you read more? {#pages}

The page on members tells how a visitor joins and a member leaves, which names the club accepts and where a member stands. Point at a step of the diagram to open it.
