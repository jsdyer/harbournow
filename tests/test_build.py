import importlib.util
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build import build
from feature_io import build_year

class BuildTests(unittest.TestCase):
    def test_static_years(self):
        self.assertEqual(build_year("199100"), "1991")
        self.assertEqual(build_year("202505"), "2025")
        self.assertEqual(build_year("2018"), "2018")
        self.assertEqual(build_year("2023058.0"), "")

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

    def test_pilotage_links_survive_register_refresh(self):
        build()
        base = 'https://coolcode.ca/harbournow/pilotage-fees/'
        self.assertIn(base, (ROOT/'dist/sitemap.xml').read_text())
        self.assertIn('rel="canonical" href="'+base+'"', (ROOT/'dist/pilotage-fees/index.html').read_text())
        for page in ['dist/index.html','dist/vessel-register/index.html','scripts/feature.html']:
            self.assertIn('pilotage-fees/', (ROOT/page).read_text())
