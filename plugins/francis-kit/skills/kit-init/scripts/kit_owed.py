"""How the list of what is owed, `docs/OWED.md`, is read (056): by the doctor from the disk, by release_check.py
from a commit. It is read by the form `STANDARD.md`, "What is owed", gives, and by no other: a text that is not in
the form is a line of its own whose kind cannot be read. It holds a release and is named, under `## Closed` too, since
a person may read it as the end of what is closed.
"""
import datetime
import re

FILE = 'docs/OWED.md'
START = re.compile(r'[-*+]\s+(run|proof|work)\s*:\s*(.*)', re.I)
PART = re.compile(r'[-*+](?!\s*:)\s([^:]*):\s*(.*)')
BULLET = re.compile(r'(?:[-*+]|\d+[.)])\s+')
# A text that opens with `proof`, whatever marks stand before it, and as a kind where a colon follows.
PROOF = re.compile(r'[\W\d_]*(?:\[x\][\W_]*)?proof([\W_]*[:：])?', re.I)
NOT_TEXT = re.compile(r'<!--|^(?:(?:[-*+]|\d+[.)])\s+)*(?:```|~~~)')
HEADING = re.compile(r'#{1,6}(?:\s|$)')
UNDERLINE = re.compile(r'(?:-+|=+)')             # it makes a heading of the text above it


class Line:
    """One line of the list. `kind` is None where the text is not in the form."""

    def __init__(self, at, kind, owed, closed):
        self.at, self.kind, self.owed, self.closed = at, kind, owed, closed
        self.fields = {}

    def day(self, name):
        """The day a field opens with, or None."""
        try:
            return datetime.datetime.strptime(self.fields.get(name, '')[:10], '%Y-%m-%d').date()
        except ValueError:
            return None

    def lacks(self, several):
        """What the line does not hold of 056/FR-002 and 056/FR-003; `several` where the repository holds several projects."""
        if self.kind is None:
            return ['the form of a line or a part (STANDARD.md, "What is owed")']
        needed = ['why', 'who', 'written', 'closes'] + ['project'] * several + ['due'] * (self.kind == 'work')
        needed += ['closed'] * self.closed
        return (['what is owed'] if not self.owed.strip() else []) \
            + [n for n in needed if not (self.day(n) if n in ('written', 'due') else self.fields.get(n, '').strip())]

    def lapsed(self, today):
        return not self.closed and self.day('due') is not None and self.day('due') < today

    def holds(self):
        """True where the line holds an ordinary release back (053/FR-009): `closes` was written when the line was
        opened, so a closed proof says under `closed` what closed it."""
        return self.kind is None or (self.kind == 'proof' and not (self.closed and self.fields.get('closed', '').strip()))

    def named(self, file=FILE):
        return f"{file}:{self.at} {self.kind + ': ' if self.kind else ''}{self.owed}"


def _goes_on(said, indent):
    """True where a text under a line is in the form: a part at two or three blanks, or a text that goes on, which is
    no bullet unless it stands deeper."""
    proof = PROOF.match(said)
    if indent < 2 or NOT_TEXT.search(said) or (proof and proof[1]):
        return False
    if indent > 3:
        return True
    return bool(PART.fullmatch(said) and not proof) if BULLET.match(said) else not (HEADING.match(said) or UNDERLINE.fullmatch(said))


def lines_of(text):
    """The lines of the list, with each text that is not in the form as one of them."""
    found, closed, line, field = [], False, None, None      # `line` is the one the next part belongs to
    for at, raw in enumerate(text.split('\n'), 1):
        wide = raw.expandtabs(4)
        said, indent = wide.strip(), len(wide) - len(wide.lstrip())
        if not said:
            continue
        edge = indent == 0 and '<!--' not in said           # what a comment opens would hide is not known
        if edge and HEADING.match(said):
            if re.match(r'##?(?:\s|$)', said):
                closed = re.fullmatch(r'##\s+Closed[\s#]*', said, re.I) is not None
            line = None
            continue
        start = START.fullmatch(said) if edge else None
        if start:
            line, field = Line(at, start[1].lower(), start[2], closed), None
            found.append(line)
        elif not line or not _goes_on(said, indent):
            other = Line(at, None, said, closed)
            found.append(other)
            if indent < 2 and (not line or BULLET.match(said)):
                line, field = other, None           # the parts below a bullet are its own, not those of the line before
        else:
            part = PART.fullmatch(said) if indent < 4 else None
            if part:
                field = part[1].strip().lower()
                line.fields[field] = part[2]
            elif field:
                line.fields[field] += ' ' + said
            else:
                line.owed += ' ' + said
    return found


def shown(lines, several, today):
    """What the doctor prints (056/FR-006): each open line, the lapsed ones first, then each closed one that lacks something."""
    out = []
    for line in sorted(lines, key=lambda l: (l.closed, not l.lapsed(today))):
        lacks = line.lacks(several)
        if line.closed and not lacks:
            continue
        said = 'LAPSED ' if line.lapsed(today) else 'closed, ' if line.closed else ''
        said += line.named()
        due = line.day('due')
        said += f' (due {due})' if due and not line.closed else ''
        out.append(said + (f"; lacks {', '.join(lacks)}" if lacks else ''))
    return out
