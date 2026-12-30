#!/usr/bin/env python3
"""seocheck.py - check a YouTube description, its chapters and tags against YouTube's own rules."""
import os
import re

DESC_MAX = 5000      # YouTube's description limit
PREVIEW = 150        # roughly what search and the watch page show before "...more"
TAGS_MAX = 500       # YouTube's limit for all tags together
CHAPTER_MIN = 10     # seconds
HASHTAGS_SHOWN = 3   # the first three appear above the title
HASHTAGS_MAX = 60    # past this YouTube ignores every hashtag on the video

STAMP = re.compile(r'^\s*\(?((?:\d{1,2}:)?\d{1,2}:\d{2})\)?\s*[-–—:|.)]?\s*(.*)$')


def secs(s):
    v = 0
    for p in s.split(':'):
        v = v * 60 + int(p)
    return v


def clock(t):
    return f'{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}' if t >= 3600 else f'{t // 60}:{t % 60:02d}'


def chapters(text, length=None):
    found = []
    for line in text.splitlines():
        m = STAMP.match(line)
        if m:
            found.append((secs(m.group(1)), m.group(2).strip() or '(no name)'))
    problems = []
    if not found:
        return found, ['no chapters: lines that start with a time, like "0:00 Intro"']
    if found[0][0] != 0:
        problems.append(f'the first chapter starts at {clock(found[0][0])}: it has to be 0:00')
    if len(found) < 3:
        problems.append(f'{len(found)} chapters: YouTube needs at least 3')
    for (a, name), (b, _) in zip(found, found[1:]):
        if b <= a:
            problems.append(f'{clock(b)} comes after {clock(a)}: chapters must go in order')
        elif b - a < CHAPTER_MIN:
            problems.append(f'"{name}" is {b - a} s long: each chapter needs {CHAPTER_MIN} s or more')
    if length is not None:
        last, name = found[-1]
        if last >= length:
            problems.append(f'"{name}" starts at {clock(last)}, after the video ends ({clock(length)})')
        elif length - last < CHAPTER_MIN:
            problems.append(f'"{name}" is {length - last} s long: each chapter needs {CHAPTER_MIN} s or more')
    return found, problems


def tag_char_total(items):
    return sum(len(t) + (2 if ' ' in t else 0) for t in items) + max(0, len(items) - 1)
