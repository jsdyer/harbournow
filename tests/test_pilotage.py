import hashlib
import unittest
from unittest.mock import patch
from urllib.parse import urljoin

from scripts import check_pilotage as guide


class PilotageGuideTests(unittest.TestCase):
    def test_each_calculator_edition_is_required_and_verified(self):
        docs = {path: path.encode() for path in guide.REVIEWED}
        expected = {path: hashlib.sha256(data).hexdigest() for path, data in docs.items()}
        urls = {urljoin(guide.INDEX, path): data for path, data in docs.items()}
        def check(paths, responses=urls):
            html = ''.join(f'<a href="{path}#section">Guide</a>' for path in paths)
            guide.check(lambda url: html.encode() if url == guide.INDEX else responses[url])
        with patch.object(guide, 'REVIEWED', expected):
            check(docs)
            check([*urls, *guide.ARCHIVED])
            with self.assertRaisesRegex(SystemExit, 'links'):
                check([*docs, '/new.pdf'])
            for path in docs:
                with self.assertRaisesRegex(SystemExit, 'links'):
                    check(set(docs) - {path})
                with self.assertRaisesRegex(SystemExit, 'PDF changed'):
                    check(docs, {**urls, urljoin(guide.INDEX, path): b'changed'})
