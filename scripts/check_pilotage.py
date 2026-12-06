"""Alert on a changed PPA edition or replaced PDF. Never promote rates automatically."""
import hashlib
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin
from urllib.request import urlopen

INDEX = 'https://www.ppa.gc.ca/customer-guide'
GUIDE = '/standard/pilotage/2026-04/Customer%20Guide%20-%202026.pdf'
KNOWN = {unquote(GUIDE), '/standard/pilotage/2024-12/Customer Guide - January 2025.pdf'}
DIGEST = '4ace7f261525237be6cddb03e61d9c04ad0bd29c3bb40ee46882f29d827de75c'


class Guides(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        href = unquote(dict(attrs).get('href') or '').split('?')[0].split('#')[0]
        if tag == 'a' and href.lower().endswith('.pdf'):
            self.paths.add(href.removeprefix('https://www.ppa.gc.ca'))


if __name__ == '__main__':
    parser = Guides()
    with urlopen(INDEX, timeout=35) as response:
        parser.feed(response.read().decode())
    if unquote(GUIDE) not in parser.paths or parser.paths - KNOWN:
        raise SystemExit(f'Review PPA guide links and calculator rates at {INDEX}: {sorted(parser.paths)}')
    with urlopen(urljoin(INDEX, GUIDE), timeout=35) as response:
        if hashlib.sha256(response.read()).hexdigest() != DIGEST:
            raise SystemExit('PPA PDF changed. Review the pilotage calculator before updating the digest.')
    print('PPA guide links and 2026 PDF match the reviewed edition.')
