import importlib.util
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build import build

class BuildTests(unittest.TestCase):
    def test_public_bundle_excludes_backend_and_credentials(self):
        build()
        output=ROOT/'dist'
        self.assertTrue((output/'index.html').exists())
        self.assertTrue((output/'harbours.json').exists())
        self.assertFalse((output/'.env').exists())
        self.assertFalse((output/'collector').exists())
        page=(output/'index.html').read_text()
        self.assertNotIn('{{',page)
        self.assertIn('Loading harbour settings',page)
        self.assertIn('canonical',page)
        self.assertIn('https://coolcode.ca/harbournow/',page)

    def test_both_ferry_guides_are_crawlable_and_indexed(self):
        build()
        base = 'https://coolcode.ca/harbournow/'
        for port in ['halifax', 'vancouver']:
            path = 'passenger-ferries/' + port + '/'
            self.assertIn(path, (ROOT/'dist/index.html').read_text())
            self.assertIn('rel="canonical" href="'+base+path+'"', (ROOT/'dist'/path/'index.html').read_text())
            self.assertIn('<loc>'+base+path+'</loc>', (ROOT/'dist/sitemap.xml').read_text())
