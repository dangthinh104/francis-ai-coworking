# Security

The kit runs on other people's machines and in their CI: the plugin's hooks run before Claude Code's Edit, Write and Bash calls and after its Bash calls, and a project's gate checks out this repository and runs its scripts. Before a Bash call that holds the words `git` and `commit`, the plugin writes one small file in the directory `francis-kit-records` of the system's temporary directory: the commit that `HEAD` named in each repository it judges, and what it asked about. On POSIX it creates that directory readable by its owner only (`0700`), and writes nothing where it belongs to another user; on Windows the directory takes the permissions of the user's temporary directory and its owner is not checked. On both, it writes nothing where the directory is a link. The hook after the call reads and deletes the file, and each new file deletes the kit's files there older than 24 hours.

## Reporting a vulnerability

Report it privately, through **Security → Report a vulnerability** on this repository. Do not open a public issue for it.

Say what an attacker can do, and how: the input, the command or the file that triggers it, and the version of the kit (`plugin.json`, or the tag a gate pins).

## What is supported

Only the newest version. A fix is a new version: tags are never moved, and a project gets the fix by writing its gate again (`kit_scaffold.py --repo . --gate`) and updating the plugin.

## What is not a vulnerability

The hooks before a call ask and never block, the report after a Bash call neither asks nor blocks, and the README's "Known limits" names what they do not see. A way around a hook that is already named there is a known limit, not a report; one that is not named is welcome.
