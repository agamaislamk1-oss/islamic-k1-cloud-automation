#!/usr/bin/env python3
"""titlecheck.py - list the thirty title formulas, and check titles the way YouTube and a phone show them.

  python3 titlecheck.py formulas            the thirty formulas, with an example each
  python3 titlecheck.py check titles.txt    one title a line (or - for stdin)
  python3 titlecheck.py check "My Title"    a single title

Checks: YouTube refuses titles over 100 characters and the characters < and >. Phones cut a title
at around 60 characters, so anything longer loses its end in search and suggested. More than two
words in capitals reads as shouting. The same title twice is flagged.
Plain Python 3, no installs. Sends nothing anywhere.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 100       # YouTube's own limit
PHONE = 60        # about where a phone cuts the title off


def formulas():
    with open(os.path.join(HERE, 'titles.json'), encoding='utf-8') as f:
        return json.load(f)


def check(title):
    notes, ok = [], True
    n = len(title)
    if n == 0:
        return False, ['empty']
    if n > LIMIT:
        ok = False
        notes.append(f'{n} characters: YouTube takes {LIMIT} at most')
    elif n > PHONE:
        notes.append(f'{n} characters: a phone cuts it near {PHONE} ("{title[:PHONE - 3].rstrip()}...")')
    if '<' in title or '>' in title:
        ok = False
        notes.append('YouTube does not allow < or > in a title')
    caps = [w for w in re.findall(r"[A-Za-z']+", title) if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        notes.append(f'{len(caps)} words in capitals reads as shouting: {" ".join(caps)}')
    if title != title.strip():
        notes.append('spaces at the start or end')
    if re.search(r'[!?]{2,}', title):
        notes.append('repeated ! or ?')
    return ok, notes
