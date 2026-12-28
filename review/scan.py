"""Read-only comparison of public track metadata. Python 3.10+; no tokens."""
import csv
import html
import io
import json
import re
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

OWNER = 'N1ZElER/Cencers'
SOURCES = (
    ('Hazzz895/FckCensorData', 'README.md'),
    ('fcensor-data/FkCensorData', 'README.md'),
    ('Tsifrokayf/YandexMusic-Lyudskoe', 'uncensored_tracks.md'),
    ('Kochan29k/spotify-anticensor-addons', 'data/merged.json'),
    ('Diramix/FckCensorData', 'README.md'),
    ('neohdx/FckCensorData', 'README.md'),
    ('yumshanova/FckCensorData', 'README.md'),
    ('ink-fun/FckCensorData', 'README.md'),
    ('supremum76/FckCensorData', 'README.md'),
    ('Soto4ka-37/FckCensorData', 'README.md'),
    ('kotzillac/FckCensorData', 'README.md'),
    ('d1343243423234/FckCensorData', 'README.md'),
    ('ezerskijkosta33-ops/FckCensorData', 'README.md'),
    ('Kajitsy/FckCensorData', 'README.md'),
    ('aeviww/FckCensorData', 'README.md'),
    ('Palgogo/FckCensorData', 'README.md'),
    ('ezuVAPRO/FckCensorData', 'README.md'),
    ('MrRieqq/FckCensorData', 'README.md'),
    ('artikl95-source/FckCensorData', 'README.md'),
    ('S4YN3X/FkCensorData', 'README.md'),
    ('yumshanova/FkCensorDatav2', 'README.md'),
    ('thetunix/FkCensorDataYMM', 'README.md'),
    ('Roylax1337/spotify-anticensor-addons', 'data/merged.json'),
    ('Mag1c3R/Yandex-Music-UnCensored-Data', 'extra.json'),
)
NUM = re.compile(r'[1-9][0-9]{0,17}')
TR = re.compile(r'<tr\b[^>]*>(.*?)</tr>', re.S | re.I)
ANCHOR = re.compile(r'<a\b[^>]*href="https://music\.yandex\.(?:ru|com|by|kz|uz)/(?:album/\d+/)?(artist|track)/(\d+)"[^>]*>(.*?)</a>', re.I | re.S)
LINK = re.compile(r'\[((?:\\.|[^\]\\]){1,320})\]\(https://music\.yandex\.(?:ru|com|by|kz|uz)/(?:album/\d+/)?(artist|track)/(\d+)\)')
FOCUS = ('157343141', '147249589', '135337934', '114088774')
# The displayed length refers only to the standard Spotify release.
SPOTIFY = {'114088774': ('476dvxGAAmX276frToEqcy', 184000)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(url):
    req = Request(url, headers={'User-Agent':'Cencers-catalog-review/1.0'})
    with build_opener(NoRedirect()).open(req, timeout=25) as response:
        body = response.read(16_000_001)
    if len(body) > 16_000_000:
        raise ValueError('Слишком большой ответ')
    return body.decode('utf-8-sig')


def current():
    # Pin the catalog and inventory to the same commit, using tree entries only.
    api = 'https://api.github.com/repos/' + OWNER
    sha = json.loads(read(api + '/git/ref/heads/main'))['object']['sha']
    if not re.fullmatch('[a-f0-9]{40}', sha):
        raise ValueError('Некорректная версия')
    tree = json.loads(read(api + '/git/trees/' + sha + '?recursive=1'))
    if tree.get('truncated') is not False:
        raise ValueError('Неполный список файлов')
    sizes = {}
    for item in tree['tree']:
        hit = re.fullmatch(r'tracks/([1-9][0-9]{0,17})(?:\.mp3)?', item['path'])
        if hit and item['mode'] in ('100644', '100755') and item['type']=='blob':
            sizes[hit[1]] = max(sizes.get(hit[1], 0), int(item['size']))
    doc = json.loads(read(f'https://raw.githubusercontent.com/{OWNER}/{sha}/list_v2.json'))
    rows, durations = {}, {}
    for src in doc['sources']:
        for k, entry in src.get('tracks', {}).items():
            rows[k] = (', '.join(x['name'] for x in entry['artists']), entry['title'])
        for storage in src.get('tracksStorages', []):
            for entry in storage['trackIds']:
                if isinstance(entry, dict):
                    durations[str(entry['id'])] = entry.get('durationMs') or 0
                else:
                    durations[str(entry)] = 0
    if not rows or not sizes or any(not NUM.fullmatch(k) for k in rows):
        raise ValueError('Не удалось прочитать каталог или tracks')
    return rows, durations, sizes


def labels(links):
    titles = [(i, s) for kind, i, s in links if kind=='track']
    artists = [s for kind, i, s in links if kind=='artist']
    if len(titles)==1 and artists:
        k, title = titles[0]
        yield k, ', '.join(artists), title


def parse(path, data):
    if path == 'data/merged.json':
        for row in json.loads(data):
            yield str(row['id']), ', '.join(row['a']), row['t']
    elif path == 'extra.json':
        for src in json.loads(data)['sources']:
            for key, row in src['tracks'].items():
                yield key, ', '.join(a['name'] for a in row['artists']), row['title']
    elif path == 'uncensored_tracks.md':
        for line in data.splitlines():
            match = re.fullmatch(r'(.+?) — (.+?) \(id (\d+)\)', line.strip())
            if match:
                yield match[3], match[2], match[1]
    elif path == 'README.md':
        for row in TR.findall(data):
            links = ANCHOR.findall(row)
            if len(links) == 1 and links[0][0] == 'track':
                cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.I | re.S)
                if len(cells)==3 and '<' not in cells[-1]:
                    links.append(('artist', '', cells[-1]))
            yield from labels(links)
        for line in data.splitlines():
            if '/track/' not in line or len(line) > 24000:
                continue
            if line.startswith('|'):
                yield from labels([(kind, k, re.sub(r'\\(.)', r'\1', s))
                                   for s, kind, k in LINK.findall(line)])
            elif line.startswith('- ['):
                m = re.fullmatch(r'- \[(.+)\]\(https://music\.yandex\.ru/track/(\d+)\)', line.strip())
                if m and ' - ' in m[1]:
                    title, artist = m[1].rsplit(' - ', 1)
                    yield m[2], artist, title


def clean(s):
    return ' '.join(re.sub(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069\ufeff]', ' ', html.unescape(s)).split())


def source(item):
    repo, path = item
    # Fixed text documents only. Never resolve URLs contained in a catalog.
    data = read(f'https://raw.githubusercontent.com/{repo}/main/{path}')
    out = {}
    for k, who, title in parse(path, data):
        who, title = clean(who), clean(title)
        if NUM.fullmatch(k) and who and title and len(who)<600 and len(title)<320 and '://' not in who+title:
            out[k] = (who, title)
    if not out:
        raise ValueError(f'Нет данных в {repo}/{path}')
    return repo, out


def key(s):
    return re.sub(r'[\W_]+', '', s.casefold().replace('ё','е')).replace('3goth2002','3g0th2002')


def table(headers, rows):
    def cell(value):
        s = clean(str(value))
        return "'" + s if s.startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠')) else s
    out = io.StringIO(newline='')
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(headers)
    for row in rows:
        writer.writerow([cell(c) for c in row])
    return out.getvalue()


def reports(primary, results):
    own, ms, sizes = primary
    found = defaultdict(list)
    candidates, names = {}, defaultdict(list)
    for k, (who, title) in own.items():
        names[key(who), key(title)].append(k)
    for repo, entries in results:
        for k, label in entries.items():
            found[k].append(repo)
            if k not in own:
                candidates.setdefault(k, label)
    def state(k):
        if k not in sizes:
            return 'нет файла'
        if sizes[k] < 1024:
            return 'пустой файл' if not sizes[k] else 'меньше 1 КБ'
        return 'есть файл'
    def order(k):
        who, title = own.get(k) or candidates[k]
        artist = '3g0th2002' in key(who)
        return (FOCUS.index(k) if k in FOCUS else len(FOCUS), not artist, key(who), key(title), int(k))
    def row(k):
        who, title = own.get(k) or candidates[k]
        return [k, who, title, state(k), sizes.get(k, '')]
    base = ['ID', 'Исполнитель', 'Название', 'tracks', 'Байт']
    focus = [k for k, (who, title) in {**own, **candidates}.items()
             if k in FOCUS or '3g0th2002' in key(who) or key(title)=='mimimamamu']
    gaps = [k for k in own if sizes.get(k, 0) < 1024]
    new = []
    for k, (who, title) in candidates.items():
        names[key(who), key(title)].append(k)
    for k in sorted(candidates, key=order):
        who, title = candidates[k]
        same = ' '.join(i for i in names[key(who),key(title)] if i != k)
        new.append(row(k) + [same, 'архив' if int(k)>=10**14 else 'проверить', ' | '.join(found[k])])
    files = [row(k) if k in candidates else [k,'','',state(k), sizes[k]]
             for k in sorted(sizes.keys()-own.keys())]
    print(f'Каталог {len(own)} · нет файла {len(own.keys()-sizes.keys())} · '
          f'меньше 1 КБ {len(gaps)-len(own.keys()-sizes.keys())}')
    print(f'Каталогов {len(results)} · новых ID {len(new)} · файлов вне каталога {len(files)}')
    return {
        'focus.csv': table(base + ['В каталоге','Длина в каталоге, мс','Spotify ID','Spotify, мс (примерно)','Источники'],
                           [row(k) + ['да' if k in own else 'нет', ms.get(k) or '', *SPOTIFY.get(k, ('','')), ' | '.join(found[k])]
                            for k in sorted(focus, key=order)]),
        'candidates.csv': table(base + ['Похожие ID', 'Тип', 'Источники'], new),
        'missing.csv': table(base + ['Длина в каталоге, мс', 'Тип'],
                             [row(k) + [ms.get(k) or '', 'архив' if int(k)>=10**14 else 'трек']
                              for k in sorted(gaps, key=order)]),
        'unlisted.csv': table(base, files)
    }


def run(dst):
    primary = current()
    results, failed = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = [(repo, pool.submit(source, (repo, path))) for repo, path in SOURCES]
        for repo, task in pending:
            try:
                results.append(task.result())
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                failed.append(repo)
                print(f'Пропущен {repo} ({error})', file=sys.stderr)
    if not results:
        raise ValueError('Нет доступных источников')
    tables = reports(primary, results)
    if failed:
        dst = dst / 'partial'
        tables['skipped.txt'] = '\n'.join(failed) + '\n'
        print('Список неполный. Пропущенные каталоги перечислены в skipped.txt.')
    dst.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst) as temp:
        for name, body in tables.items():
            (Path(temp)/name).write_text(body, encoding='utf-8-sig', newline='')
        for name in tables:
            (Path(temp)/name).replace(dst/name)
    return dst


if __name__ == '__main__':
    try:
        folder = run(Path(__file__).resolve().parent/'output')
        print('Готово. Таблицы в папке', folder)
    except Exception as exc:
        sys.exit(f'Проверка не завершена. {exc}')
