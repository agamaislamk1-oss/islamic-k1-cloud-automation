#!/usr/bin/env python3
"""humanizer.py - take the AI tells out of a YouTube script, description or reply, then score how human it reads."""

import json
import math
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

ODD_SPACES = set('\u00a0\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000')
LINE_BREAKS = set('\u2028\u2029')
CURLY_SINGLE = '‘’‚‛′'
CURLY_DOUBLE = '“”„‟″'
EM, EN, ELLIPSIS = '—', '–', '…'
URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)+/\S*")
WORD = re.compile(r"[A-Za-z0-9][\w'-]*")
MASK_OPEN, MASK_CLOSE, CAP = '\ue000', '\ue001', '\ue010'


def load_words():
    with open(os.path.join(HERE, 'words.json'), encoding='utf-8') as f:
        data = json.load(f)
    return data.get('swap', {}), data.get('cut', []), data.get('watch', [])


def phrase_re(phrase):
    body = r'\s+'.join(re.escape(p) for p in phrase.split())
    return r"(?<![\w'])" + body + r"(?![\w'])"


def line_of(text, pos):
    return text.count('\n', 0, pos) + 1


def mask_urls(text):
    found = []

    def keep(m):
        found.append(m.group(0))
        return f'{MASK_OPEN}{len(found) - 1}{MASK_CLOSE}'

    return URL.sub(keep, text), found


def unmask(text, found):
    return re.sub(MASK_OPEN + r'(\d+)' + MASK_CLOSE, lambda m: found[int(m.group(1))], text)


def is_emoji_side(ch):
    return ord(ch) >= 0x2190 and not ch.isalnum()


def hidden_chars(text):
    """Positions of format characters a keyboard doesn't type. A joiner inside an emoji sequence is kept."""
    out = []
    for i, ch in enumerate(text):
        if unicodedata.category(ch) != 'Cf':
            continue
        if ch == '\u200d' and 0 < i < len(text) - 1 and is_emoji_side(text[i - 1]) and is_emoji_side(text[i + 1]):
            continue
        out.append(i)
    return out


def match_case(src, rep):
    if len(src) > 1 and src.isupper():
        return rep.upper()
    if src[:1].isupper():
        return rep[:1].upper() + rep[1:]
    return rep


def clean(text):
    swap, cut, _ = load_words()
    report = {'hidden': 0, 'spaces': 0, 'dashes': 0, 'quotes': 0, 'other': 0, 'swaps': [], 'cuts': []}

    drop = set(hidden_chars(text))
    out = []
    for i, ch in enumerate(text):
        if i in drop:
            report['hidden'] += 1
        elif ch in ODD_SPACES:
            out.append(' ')
            report['spaces'] += 1
        elif ch in LINE_BREAKS:
            out.append('\n')
            report['spaces'] += 1
        else:
            out.append(ch)
    text = ''.join(out)

    text, n = re.subn(r'^([ \t]*)[' + EM + EN + r'•●▪◦‣][ \t]*', r'\1- ', text, flags=re.M)
    report['other'] += n
    text, n = re.subn(r'[ \t]*' + EM + r'[ \t]*|[ \t]+' + EN + r'[ \t]+', ', ', text)
    report['dashes'] += n
    text, n = re.subn(EN, '-', text)
    report['other'] += n
    text, n = re.subn('[' + CURLY_SINGLE + ']', "'", text)
    report['quotes'] += n
    text, n = re.subn('[' + CURLY_DOUBLE + ']', '"', text)
    report['quotes'] += n
    text, n = re.subn(ELLIPSIS, '...', text)
    report['other'] += n

    text, urls = mask_urls(text)
    for key in sorted(swap, key=len, reverse=True):
        rep = swap[key]

        def do_swap(m, rep=rep):
            new = match_case(m.group(0), rep)
            report['swaps'].append((line_of(m.string, m.start()), m.group(0), new))
            return new

        text = re.sub(phrase_re(key), do_swap, text, flags=re.I)

    for phrase in sorted(cut, key=len, reverse=True):
        pattern = r'(,[ \t]*)?' + phrase_re(phrase) + r'[ \t]*([,:;.!]?)[ \t]*'

        def do_cut(m):
            report['cuts'].append((line_of(m.string, m.start()), m.group(0).strip(' ,:;.!')))
            before, after = m.group(1), m.group(2)
            cap = CAP if m.group(0).lstrip(', \t')[:1].isupper() else ''
            prev = m.string[:m.start()].rstrip(' \t')
            sentence_start = not prev or prev[-1] in '.!?\n' or prev.endswith(MASK_CLOSE)
            if before:
                if after == ',':
                    return ' '
                if after in ('.', '!', ':', ';'):
                    return after + ' '
                return ', '
            if after in ('.', '!'):
                return cap if sentence_start else after + ' '
            return cap if sentence_start else ''

        text = re.sub(pattern, do_cut, text, flags=re.I)
    text = unmask(text, urls)

    text = re.sub(r'[ \t]+([,.;:!?])', r'\1', text)
    text = re.sub(r',[ \t]*([,.;:!?])', r'\1', text)
    text = re.sub(r'([.!?])[ \t]*,', r'\1', text)
    text = re.sub(r'(?<=\S)[ \t]{2,}', ' ', text)

    def capitalise(m):
        return m.group(1) + m.group(2).upper()

    text = re.sub(r'((?:^|[.!?]\s+|\n)[ \t]*)' + CAP + r'[ \t]*([a-z])', capitalise, text)
    text = text.replace(CAP, '')
    text = '\n'.join(l.rstrip() for l in text.split('\n'))
    text = re.sub(r'\n{3,}', '\n\n', text).strip('\n') + '\n'
    return text, report
