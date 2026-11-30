import json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]

class OfficialCollectionTests(unittest.TestCase):
    def test_capture_matches_published_columns_and_dates(self):
        cfg=json.loads((ROOT/'feature.json').read_text())
        target=ROOT/'web'/cfg['route']
        data=json.loads((target/'records.json').read_text())
        self.assertTrue(data['period'] and data['checked'] and data['rows'])
        self.assertEqual(data['columns'],cfg['columns'])
        self.assertTrue(all(len(row)==len(cfg['columns']) for row in data['rows']))
        self.assertIn('https://coolcode.ca/'+cfg['repo']+'/'+cfg['route']+'/',(target/'index.html').read_text())
        for ident,row in json.loads((target/'imo.json').read_text()).items():
            self.assertEqual(ident,row[3])
            self.assertEqual(sum(int(c)*(7-i) for i,c in enumerate(ident[:6]))%10,int(ident[-1]))
