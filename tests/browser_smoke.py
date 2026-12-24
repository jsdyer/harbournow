"""CI-only browser checks against deterministic, explicitly test-only API fixtures."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import threading
import time
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'dist')))
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
url=f'http://127.0.0.1:{server.server_address[1]}'
now=time.time()
harbours=json.loads((ROOT/'config/harbours.json').read_text())['harbours']
provider='Open Waters AIS'
def iso(age=0):
    return datetime.fromtimestamp(now-age,timezone.utc).isoformat()
def mock(route):
    path=route.request.url
    old=provider=='AISStream'
    if '/api/v1/harbours' in path:data={'harbours':harbours}
    elif '/health' in path:
        data={'configured':True,'observations_fresh':not old,'feed':{'state':'connected'},
              'last_observation_at':iso(1800 if old else 0)}
        if not old:
            data['feed']['subscribed']=True
            data['coverage']={'halifax':{'last_observation_at':iso(),'fresh':True},
                             'vancouver':{'last_observation_at':iso(1800),'fresh':False},
                             'hamilton':{'last_observation_at':None,'fresh':False}}
    elif '/ships' in path:
        stale=old or 'harbour=vancouver' in path
        data={'generated_at':iso(),'ships':[] if 'harbour=hamilton' in path else [{
            'mmsi':'123456789','name':'TEST VESSEL <script>','lat':44.65,'lon':-63.565,'speed':2.1,
            'ship_type':70,'position_at':now-(1800 if stale else 0),'stale':stale,'state':{'anchored':False},
            'source':'station:demo' if not old else None}]}
    elif '/events' in path:data={'events':[{'mmsi':'123456789','name':'TEST VESSEL','kind':'entry','time':now,
                                            'source':'udp:demo' if not old else None}]}
    else:data={'track':[{'time':now-120,'lat':44.64,'lon':-63.56},{'time':now,'lat':44.65,'lon':-63.565}]}
    data['source']=provider
    route.fulfill(status=200,content_type='application/json',body=json.dumps(data),headers={'Access-Control-Allow-Origin':'*'})
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        for width in (320, 1200):
            fees=browser.new_page(viewport={'width':width,'height':800})
            fees.goto(url+'/pilotage-fees/')
            fees.wait_for_selector('#rows li')
            default_edition = fees.input_value('[name=edition]')
            fees.select_option('[name=edition]', '2027')
            assert fees.inner_text('#total') == '$6,584.88'
            assert '2027 rates' in fees.inner_text('#note')
            fees.select_option('[name=edition]', '2026')
            assert fees.inner_text('#total') == '$6,401.22'
            fees.fill('[name=minutes]', '301')
            assert fees.inner_text('#total') == '$6,707.30'
            fees.select_option('[name=route]', 'rupert')
            fees.check('[name=christmas]')
            fees.select_option('[name=notice]', 'night')
            assert 'Triple Island' in fees.inner_text('#rows')
            assert fees.evaluate('document.documentElement.scrollWidth <= innerWidth')
            fees.fill('[name=length]', '226')
            assert fees.inner_text('#total') == 'Check inputs' and not fees.inner_text('#rows')
            fees.click('button[type=reset]')
            expected = '$6,401.22' if default_edition == '2026' else '$6,584.88'
            fees.wait_for_function("cost => document.querySelector('#total').textContent === cost", arg=expected)
            assert fees.input_value('[name=edition]') == default_edition
            fees.close()
        register=browser.new_page(viewport={'width':320,'height':740})
        register.route('**/records.json',lambda route:route.fulfill(json={
            'columns':['Vessel name or official number','Register','Official number','IMO number','Year built'],
            'facet':1,'link':None,'rows':[['Example','Large','123456','','199100']]}))
        register.goto(url+'/vessel-register/?q=123456')
        year=register.locator('#rows td[data-label="Year built"]').first
        register.wait_for_function("document.getElementById('status').textContent.includes('1 match ·')")
        assert year.inner_text() == '1991' and year.get_attribute('title') == 'Register value 199100'
        assert register.evaluate('document.querySelector(".scroll").scrollWidth <= document.querySelector(".scroll").clientWidth')
        register.locator('#rows a').first.click()
        register.wait_for_function("document.querySelector('#field').value==='official'")
        register.locator('#field').select_option('imo')
        assert 'No records' in register.locator('#status').inner_text()
        register.locator('#clear').click()
        assert register.locator('#field').input_value()==''
        register.close()
        page=browser.new_page(viewport={'width':1440,'height':1000})
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        offline_config=json.loads((ROOT/'web/config.json').read_text());offline_config['api_base']=''
        page.route('**/config.json',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps(offline_config)))
        page.route('**/api/v1/**',lambda route:route.fulfill(status=404,body='not connected'))
        def schedule(route):
            is_halifax = route.request.url.endswith('/HAL.json')
            payload = {'code': 'HAL' if is_halifax else 'VAN',
                       'timezone': 'America/Halifax' if is_halifax else 'America/Vancouver',
                       'season': None if is_halifax else 2099,
                       'status': 'unavailable' if is_halifax else 'ok',
                       'check_outcome': 'policy' if is_halifax else None,
                       'count': 0 if is_halifax else 1,
                       'checked_at': None if is_halifax else '2026-12-01T09:00:00Z',
                       'attempted_at': '2026-12-01T09:00:00Z',
                       'calls': [] if is_halifax else [{'ship':'Scheduled example', 'date':'2099-05-01',
                                                         'arrival':None, 'departure':'17:00'}]}
            route.fulfill(status=200, json=payload, headers={'Access-Control-Allow-Origin':'*'})
        def ferry_profile(route):
            name = route.request.url.rsplit('/',1)[-1]
            files = {
                'seabus.json':{'edition':2025,'retrieved':'2026-11-24','entries':{'2025|Fall|MF':{
                    'Northbound':{'16':875.96},'Southbound':{'16':1052.1}}}},
                'status.json':{'start':'2026-01-01','end':'2026-01-31','retrieved':'2026-02-01'},
                'profile.json':[['FerryWH','2026-01',0,8,120,4],['FerryHW','2026-01',0,8,0,2]],
            }
            route.fulfill(json=files[name],headers={'Access-Control-Allow-Origin':'*'})
        page.route('**/ferrycountss/data/*.json',ferry_profile)
        page.route('**/portwindow/data/ports/*.json',schedule)
        page.goto(url+'/index.html?harbour=vancouver&hour=16&days=MF&season=2025%7CFall');page.wait_for_selector('#map svg')
        page.get_by_text('Scheduled example',exact=True).wait_for()
        page.locator('[data-ferry="rows"]').get_by_text('1,052.1').wait_for()
        assert page.locator('[data-ferry="hour"]').input_value()=='16'
        page.locator('[data-ferry="earlier"]').click()
        assert page.locator('[data-ferry="hour"]').input_value()=='15'
        page.locator('[data-ferry="later"]').click()
        hour_link=page.locator('[data-ferry="share"]').get_attribute('href')
        assert all(part in hour_link for part in ['harbour=vancouver','season=2025%7CFall','hour=16','days=MF','#ferry-activity'])
        page.locator('[data-ferry="rows"]').get_by_text('1,052.1').wait_for()
        assert not page.locator('[data-ferry="dates"]').is_visible()
        assert page.locator('#cruise-calls tbody tr').count()==1
        assert 'Unpublished' in page.locator('#cruise-calls tbody').inner_text()
        page.select_option('#map-view','english-bay')
        assert 'view=english-bay' in page.url and 'hour=16' in page.url
        page.reload()
        page.wait_for_function("document.querySelector('#map-view').value==='english-bay'")
        page.click('#recenter')
        assert 'whole harbour' in page.inner_text('#in-view')
        page.locator('#harbour').select_option('halifax')
        assert 'view=' not in page.url and page.input_value('#map-view')==''
        page.select_option('#map-view','bedford-basin')
        assert 'view=bedford-basin' in page.url
        page.select_option('#map-view','')
        page.get_by_text('Port Window has no verified call table',exact=False).wait_for()
        assert 'before the schedule download' in page.locator('#cruise-calls [data-schedule-status]').inner_text()
        assert 'number of scheduled calls is unknown' in page.locator('#cruise-calls [data-schedule-status]').inner_text()
        assert not page.locator('#cruise-calls table').is_visible()
        assert page.locator('#cruise-calls nav a').first.get_attribute('href').endswith('?port=HAL')
        page.locator('[data-ferry="route"]').select_option('1')
        page.locator('[data-ferry="hour"]').select_option('8')
        assert page.locator('[data-ferry="rows"] tr').last.locator('td').first.inner_text()=='30'
        assert page.locator('[data-ferry="dates"]').is_visible()
        page.locator('[data-ferry="hour"]').select_option('0')
        assert page.locator('[data-ferry="earlier"]').is_disabled()
        page.locator('[data-ferry="hour"]').select_option('23')
        assert page.locator('[data-ferry="later"]').is_disabled()
        page.locator('[data-ferry="hour"]').select_option('8')
        hour_link=page.locator('[data-ferry="share"]').get_attribute('href')
        assert all(part in hour_link for part in ['harbour=halifax','ferry=woodside','hour=8','#ferry-activity'])
        assert 'season=' not in hour_link
        page.locator('[data-ferry="day"]').select_option('sun')
        assert page.locator('[data-ferry="rows"]').get_by_text('No published figure').count()==2
        assert 'Collector not connected' in page.locator('#connection-banner').inner_text()
        page.click('#mix-example summary')
        page.wait_for_function("document.getElementById('mix-saved').textContent.includes('88 of 259')")
        page.click('#mix-example summary')
        page.locator('.settings summary').click();page.locator('#endpoint').fill('https://harbour.example.test')
        page.unroute('**/api/v1/**');page.route('https://harbour.example.test/api/v1/**',mock)
        page.get_by_role('button',name='Connect',exact=True).click()
        page.wait_for_selector('.vessel-row')
        assert page.locator('#count').inner_text()=='1'
        assert 'Cargo' in page.inner_text('#mix-live') and '1 of 1' in page.inner_text('#mix-live')
        # Switch periods while the first response is pending. A late response
        # must never supply rows or an export for a different selected period.
        held=[]
        page.route('**/events?*hours=168',lambda route:held.append(route))
        page.route('**/events?*hours=720',lambda route:route.fulfill(
            json={'source':provider,'events':[{'source':'station:month','name':'MONTH ONLY','kind':'entry','time':now,'mmsi':'123456789'}]},
            headers={'Access-Control-Allow-Origin':'*'}))
        with page.expect_request('**/events?*hours=168'):
            page.select_option('#period','168')
        page.select_option('#period','720')
        assert 'TEST VESSEL' not in page.inner_text('#events')
        assert page.locator('#export').is_disabled()
        mock(held[0])
        page.locator('#events').get_by_text('MONTH ONLY').wait_for()
        assert page.locator('#export').is_enabled()
        with page.expect_download() as capture:
            page.locator('#export').click()
        exported=capture.value.path().read_text()
        assert 'MONTH ONLY' in exported and 'station:month' in exported
        assert 'ODbL' in exported and 'https://harbour.example.test/api/v1/database' in exported
        page.locator('.vessel-row').click()
        assert 'Volunteer station' in page.inner_text('#detail')
        assert 'station:demo' not in page.inner_text('#detail')
        for pane in ('#map-credit','#diary-credit'):
            assert 'Open Waters AIS volunteer database' in page.inner_text(pane)
            assert page.locator(pane+' a[href$="/database"]').get_attribute('href')=='https://harbour.example.test/api/v1/database'
            assert page.locator(pane+' a[href$="/licence"]').get_attribute('href')=='https://harbour.example.test/api/v1/licence'
        assert page.locator('#detail h2').inner_text()=='TEST VESSEL <script>'
        page.locator('#search').fill('not present');assert page.locator('.vessel-row').count()==0
        assert 'No matching' in page.inner_text('#mix-live')
        assert page.locator('#locate').is_disabled()
        page.locator('#clear-filters').click()
        assert not page.input_value('#search') and page.locator('.vessel-row').count()==1
        page.locator('#locate').click()
        assert page.locator('#overlay .vessel').count()==1
        assert page.locator('#map-title').evaluate('node=>document.activeElement===node')
        page.locator('#show-list').click()
        assert page.url.endswith('#vessel-title')
        page.locator('#recenter').click()
        (ROOT/'browser-checks').mkdir(exist_ok=True)
        page.screenshot(path=str(ROOT/'browser-checks/desktop.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(ROOT/'browser-checks/mobile.png'),full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        assert not errors,errors
        default_page=browser.new_page()
        default_errors=[];default_page.on('pageerror',lambda error:default_errors.append(str(error)))
        default_origin=json.loads((ROOT/'web/config.json').read_text())['api_base']
        default_page.route('**/ferrycountss/data/*.json',ferry_profile)
        default_page.route('**/portwindow/data/ports/*.json',schedule)
        default_page.route(default_origin+'/api/v1/**',mock)
        default_page.goto(url+'/index.html')
        default_page.wait_for_selector('.vessel-row')
        assert default_page.locator('#count').inner_text()=='1'
        assert 'Observations connected' in default_page.locator('#connection-banner').inner_text()
        assert not default_errors,default_errors
        harbours.extend(json.loads((ROOT/'config/optional-ports.json').read_text()))
        default_page.goto(url+'/index.html?harbour=victoria')
        default_page.wait_for_function("document.querySelector('#harbour').value==='victoria'")
        default_page.wait_for_selector('.vessel-row')
        assert default_page.locator('#anchor-count').is_hidden()
        assert default_page.locator('#cruise-calls').is_hidden()
        assert default_page.locator('#ferry-activity').is_hidden()
        assert default_page.locator('.piers a[href="#ferry-activity"]').is_hidden()
        assert default_page.locator('.piers a[href="#cruise-calls"]').is_hidden()
        assert 'unavailable' in default_page.inner_text('#boundary-note')
        assert not default_errors,default_errors
        default_page.set_viewport_size({'width':320,'height':790})
        default_page.locator('#coverage-summary').click()
        assert '1 of 10 reporting' in default_page.inner_text('#coverage-summary')
        assert default_page.locator('#coverage-list li').count()==10
        assert 'No position on record' in default_page.inner_text('#coverage-list')
        assert 'Older' in default_page.inner_text('#coverage-list')
        assert default_page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        default_page.select_option('#harbour','vancouver')
        default_page.wait_for_function("document.querySelector('#connection-banner').textContent.includes('No recent positions')")
        assert default_page.inner_text('#count')=='0'
        assert 'older positions' in default_page.inner_text('#map-empty')
        default_page.locator('#stale').check()
        assert 'Older position' in default_page.inner_text('#vessels')
        default_page.select_option('#harbour','hamilton')
        default_page.wait_for_function("document.querySelector('#connection-banner').textContent.includes('No local position')")
        assert 'No positions available' in default_page.inner_text('#map-empty')
        provider='AISStream'
        default_page.goto(url+'/index.html?harbour=halifax')
        default_page.get_by_text('Waiting for fresh observations',exact=True).wait_for()
        assert 'connection is open' in default_page.inner_text('#connection-banner')
        assert 'AISStream' in default_page.inner_text('#map-credit')
        assert 'Open Waters' not in default_page.inner_text('#diary-credit')
        assert not default_page.locator('a[href$="/api/v1/database"]').count()
        assert default_page.locator('#export').is_disabled()
        assert default_page.locator('#reception').is_hidden()
        provider='Open Waters AIS'
        default_page.click('#refresh')
        default_page.get_by_text('Observations connected',exact=True).wait_for()
        assert 'Open Waters' in default_page.inner_text('#diary-credit')
        assert default_page.locator('#export').is_enabled()
        default_page.unroute(default_origin+'/api/v1/**')
        default_page.route(default_origin+'/api/v1/**',lambda route:route.fulfill(status=503,body='offline'))
        default_page.goto(url+'/index.html?harbour=vancouver')
        default_page.get_by_text('Scheduled example',exact=True).wait_for()
        default_page.get_by_text('Collector unavailable',exact=True).wait_for()
        assert not default_errors,default_errors
        browser.close()
finally:
    server.shutdown();server.server_close();thread.join()
