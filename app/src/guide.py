"""Compile the small, deliberately limited Markdown subset used by the offline manual."""
from html import escape
import json
import re


def inline(s):
    chunks = re.split(r'(\x60[^\x60]+\x60|\*\*[^*]+\*\*)', s)
    buf = []
    for i, chunk in enumerate(chunks):
        if i % 2:
            tag, n = ('strong', 2) if chunk.startswith('**') else ('code', 1)
            buf.append(f'<{tag}>{escape(chunk[n:-n])}</{tag}>')
        else:
            if '**' in chunk or '\x60' in chunk:
                raise ValueError('Unclosed inline formatting in ' + s)
            buf.append(escape(chunk))
    return ''.join(buf)


def block(raw):
    lines = raw.strip().splitlines()
    if not lines:
        return ''
    if lines[0].startswith('|'):
        cells = [[cell.strip() for cell in row.strip('|').split('|')] for row in lines]
        if len(cells) < 3 or not all(len(row) == len(cells[0]) for row in cells) or not all(
                re.fullmatch('-{3,}', cell) for cell in cells[1]):
            raise ValueError('Invalid manual table ' + lines[0])

        def row_html(values, tag):
            return '<tr>' + ''.join(f'<{tag}>{inline(v)}</{tag}>' for v in values) + '</tr>'

        return ('<div class="helpTable"><table><thead>' + row_html(cells[0], 'th')
                + '</thead><tbody>' + ''.join(row_html(r, 'td') for r in cells[2:])
                + '</tbody></table></div>')
    for tag, prefix in (('ul', '- '), ('ol', r'\d+\. ')):
        if re.match(prefix, raw):
            if not all(re.match(prefix, line) for line in lines):
                raise ValueError('Invalid manual list ' + raw)
            items = ''.join('<li>' + inline(re.sub('^'+prefix, '', line)) + '</li>' for line in lines)
            return f'<{tag}>{items}</{tag}>'
    if raw.startswith('> '):
        return '<blockquote>' + inline(raw[2:]) + '</blockquote>'
    if raw.startswith('#'):
        raise ValueError('Unknown manual heading ' + raw)
    return '<p>' + inline(raw) + '</p>'


def manual_data(path):
    md = path.read_text(encoding='utf-8-sig').strip() + '\n'
    top, *rest = md.split('\n## ')
    title, intro = top.removeprefix('# ').split('\n\n', 1)
    chapters = []
    for part in rest:
        name, *items = part.split('\n### ')
        if not items or '\n' in name.strip():
            raise ValueError('Missing topics in ' + name)
        tasks = []
        for item in items:
            heading, body = item.strip().split('\n', 1)
            markup = ''.join(block(b.strip()) for b in body.strip().split('\n\n'))
            tasks.append({'name': heading.strip(), 'html': markup})
        chapters.append({'name': name.strip(), 'tasks': tasks})
    if not chapters or len({c['name'] for c in chapters}) != len(chapters):
        raise ValueError('Empty or repeated chapter')
    content = {'title': title, 'intro': block(intro.strip()), 'chapters': chapters, 'md': md}
    return 'const helpManual=' + json.dumps(content, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c') + ';'
