"""Keep public vessel particulars with unambiguous official-number and IMO lookups."""
from feature_io import refresh, ROOT
from collections import defaultdict
import json
import openpyxl
def collect(get,c):
    rows=[]
    for i,series in enumerate(['Large Vessel Register','Small Commercial Vessel Register']):
        book=openpyxl.load_workbook(get(['vessel-large.xlsx','vessel-small.xlsx'][i],c['inputs'][i]),read_only=True,data_only=True)
        records=book.active.values
        header=next(row for row in records if 'Official Number' in row)
        for values in records:
            r=dict(zip(header,values))
            if not r.get('Official Number'):continue
            def v(k):return str(r.get(k) or '').strip()
            official=v('Official Number')
            rows.append([v('Vessel Name') or official,series,official,v('IMO Vessel Number'),v('Year of Build'),v('Port of Registry'),v('Gross Tonnage') or v('Vessel Gross Tonnage'),v('Vessel Descriptor') or v('Main Descriptor')])
        book.close()
    by_imo=defaultdict(list)
    for row in rows:
        imo=row[3]
        if len(imo)==7 and imo.isdigit() and sum(int(ch)*(7-i) for i,ch in enumerate(imo[:6]))%10==int(imo[-1]):
            by_imo[imo].append(row)
    lookup={imo:matches[0] for imo,matches in by_imo.items() if len(matches)==1}
    if not lookup:raise ValueError('No unique IMO matches')
    (ROOT/'web'/c['route']/'imo.json').write_text(json.dumps(lookup,ensure_ascii=False,separators=(',',':'))+'\n')
    return sorted(rows,key=lambda r:r[0]),'Transport Canada large and small commercial registry editions'
if __name__=='__main__':refresh(collect)
