"""Alert on a changed PPA edition or replaced PDF. Never promote rates automatically."""
import hashlib
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin
from urllib.request import urlopen

INDEX = 'https://www.ppa.gc.ca/customer-guide'
REVIEWED = {
    '/standard/pilotage/2026-04/Customer%20Guide%20-%202026.pdf':
        '4ace7f261525237be6cddb03e61d9c04ad0bd29c3bb40ee46882f29d827de75c',
    '/standard/pilotage/2026-12/PPA%20Customer%20Guide%20to%20Charges%202027_0.pdf':
        '3c024f4cdd1119a9132fe2239f88228332fb44723a2ec3b04bdbec7cb842d6b2',
}
ARCHIVED = {'/standard/pilotage/2024-12/Customer Guide - January 2025.pdf'}


class Guides(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        href = unquote(dict(attrs).get('href') or '').split('?')[0].split('#')[0]
        if tag == 'a' and href.lower().endswith('.pdf'):
            self.paths.add(href.removeprefix('https://www.ppa.gc.ca'))


def check(fetch):
    parser = Guides()
    parser.feed(fetch(INDEX).decode())
    required = {unquote(path) for path in REVIEWED}
    if not required <= parser.paths or parser.paths - required - ARCHIVED:
        raise SystemExit(f'Review PPA guide links and calculator rates at {INDEX}: {sorted(parser.paths)}')
    for path, digest in REVIEWED.items():
        if hashlib.sha256(fetch(urljoin(INDEX, path))).hexdigest() != digest:
            raise SystemExit(f'PPA PDF changed at {path}. Review calculator rates before updating the digest.')


def download(url):
    with urlopen(url, timeout=35) as response:
        return response.read()


if __name__ == '__main__':
    check(download)
    print('PPA guide links and both 2026 and 2027 PDFs match the reviewed editions.')
