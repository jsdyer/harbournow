import asyncio
import copy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from collector.model import normalize, inside, parse_time
from collector.store import Store
from collector.app import BoundedHTTPServer, handler_factory, load_config, maintenance, collect, stream_failure_reason, StreamFailure
from collector.openwaters import boxes, observation, session
from collector.model import utc

ROOT = Path(__file__).resolve().parents[1]


def config():
    return {"retention_days": 30,"stale_seconds":900,"transition_gap_seconds":600,"track_interval_seconds":60,"harbours":[{"id":"test","name":"Test Harbour","timezone":"UTC","center":[0,0],"zoom":12,"subscription_bbox":[[-3,-3],[3,3]],"boundary":[[-1,-1],[-1,1],[1,1],[1,-1]],"anchorage":[[-0.5,-0.5],[-0.5,0.5],[0.5,0.5],[0.5,-0.5]],"boundary_note":"Test geometry"}]}


def point(stamp,lat=0,lon=0,speed=5):
    return {"source":"station:example","mmsi":"123456789","name":"Test ship","lat":lat,"lon":lon,"speed":speed,"position_at":stamp,"observed_at":stamp}


class NormalizationTests(unittest.TestCase):
    def envelope(self):
        return {"MessageType":"PositionReport","MetaData":{"MMSI":123456789,"ShipName":"SHIP@@@@"},"Message":{"PositionReport":{"Valid":True,"Latitude":44.6,"Longitude":-63.5,"Sog":102.3,"Cog":360,"TrueHeading":511}}}

    def test_sentinel_values_are_unknown(self):
        value=normalize(self.envelope(),10000)
        self.assertEqual(value["name"],"SHIP")
        for key in ["speed","course","heading"]:self.assertIsNone(value[key])

    def test_bad_positions_and_mmsi_are_rejected(self):
        for bad in [91,float('nan'),True]:
            e=self.envelope();e["Message"]["PositionReport"]["Latitude"]=bad
            self.assertIsNone(normalize(e,10000))
        e=self.envelope();e["MetaData"]["MMSI"]="123";self.assertIsNone(normalize(e,10000))

    def test_invalid_flag_and_non_vessel_messages_are_rejected(self):
        e=self.envelope();e["Message"]["PositionReport"]["Valid"]=False;self.assertIsNone(normalize(e,10000))
        e=self.envelope();e["MessageType"]="BaseStationReport";self.assertIsNone(normalize(e,10000))

    def test_static_message_preserves_missing_fields(self):
        e={"MessageType":"StaticDataReport","MetaData":{"MMSI":123456789},"Message":{"StaticDataReport":{"ReportA":{"Valid":True,"Name":"NEW NAME"}}}}
        result=normalize(e,10000);self.assertEqual(result["name"],"NEW NAME");self.assertNotIn("lat",result);self.assertNotIn("destination",result)

    def test_timestamp_validation(self):
        self.assertEqual(parse_time(None,10000),10000)
        self.assertIsNone(parse_time("not a date",10000))
        self.assertIsNone(parse_time("2030-01-01T00:00:00Z",10000))

    def test_long_range_unavailable_speed_is_not_63_knots(self):
        envelope={'MessageType':'LongRangeAisBroadcastMessage','MetaData':{'MMSI':123456789},'Message':{'LongRangeAisBroadcastMessage':{'Valid':True,'Latitude':0,'Longitude':0,'Sog':63,'Cog':511}}}
        observation=normalize(envelope,10000)
        self.assertIsNone(observation['speed']);self.assertIsNone(observation['course'])
        envelope['Message']['LongRangeAisBroadcastMessage']['Sog']=62
        self.assertEqual(normalize(envelope,10001)['speed'],62)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store=Store(':memory:',config())
    def tearDown(self):self.store.db.close()
    def state(self):return self.store.snapshot('test',11000)[0]['state']

    def test_initial_discovery_is_not_arrival(self):
        self.store.ingest(point(10000));self.assertEqual(self.store.events('test',0),[])

    def test_crossing_requires_two_reports_and_bounce_does_not_count(self):
        for p in [point(10000,lat=2),point(10060),point(10120,lat=2)]:self.store.ingest(p)
        self.assertEqual(self.store.events('test',0),[])
        self.store.ingest(point(10180));self.store.ingest(point(10240))
        self.assertEqual([e['kind'] for e in self.store.events('test',0)],['entry'])

    def test_gap_does_not_invent_arrival_or_anchor_dwell(self):
        self.store.ingest(point(10000,lat=2));self.store.ingest(point(11000,speed=0));self.store.ingest(point(11120,speed=0))
        self.assertEqual([e['kind'] for e in self.store.events('test',0)],['anchor_observed'])
        self.assertEqual(self.state()['anchor_since'],11000)
        self.store.ingest(point(12000,speed=0));self.assertFalse(self.state()['anchored'])

    def test_boundary_change_resets_without_fake_crossing(self):
        self.store.ingest(point(10000,lat=2))
        self.store.config['harbours'][0]['boundary']=[[-2.5,-2.5],[-2.5,2.5],[2.5,2.5],[2.5,-2.5]]
        self.store.ingest(point(10060,lat=2));self.store.ingest(point(10120,lat=2))
        self.assertEqual(self.store.events('test',0),[])

    def test_anchor_requires_dwell_and_zone(self):
        self.store.ingest(point(10000,speed=0));self.store.ingest(point(10060,speed=0));self.assertFalse(self.state()['anchored'])
        self.store.ingest(point(10120,speed=0));self.assertTrue(self.state()['anchored'])
        self.store.ingest(point(10180,lat=.8,speed=0));self.assertFalse(self.state()['anchored'])

    def test_out_of_order_and_out_of_area_are_rejected(self):
        self.store.ingest(point(10000));self.assertFalse(self.store.ingest(point(9999)))
        self.assertFalse(self.store.ingest(point(10060,lat=50)))

    def test_track_sampling_and_retention(self):
        for stamp in [10000,10001,10059,10060]:self.store.ingest(point(stamp))
        self.assertEqual(len(self.store.track('123456789',0)),2)
        self.store.prune(10000+31*86400);self.assertEqual(self.store.track('123456789',0),[])
        self.assertEqual(self.store.snapshot('test',10000+31*86400),[])

    def test_static_data_does_not_make_position_fresh(self):
        self.store.ingest(point(10000));self.store.ingest({'source':'udp:demo','mmsi':'123456789','observed_at':12000,'static_at':12000,'destination':'Halifax'})
        ship=self.store.snapshot('test',12000)[0];self.assertEqual(ship['position_at'],10000);self.assertTrue(ship['stale']);self.assertEqual(ship['destination'],'Halifax')

    def test_split_static_reports_preserve_fields_from_the_other_valid_part(self):
        self.store.ingest(point(10000))
        self.store.ingest({'source':'udp:demo','mmsi':'123456789','observed_at':10001,'static_at':10001,'name':'KNOWN NAME','ship_type':70,'callsign':'KNOWN'})
        part_a={'MessageType':'StaticDataReport','MetaData':{'MMSI':123456789,'ShipName':'STALE META'},'Message':{'StaticDataReport':{'Valid':True,'ReportA':{'Valid':True,'Name':'NEW NAME'},'ReportB':{'Valid':False,'ShipType':0,'CallSign':''}}}}
        self.store.ingest(dict(normalize(part_a,10002),source="udp:test"))
        ship=self.store.snapshot('test',10002)[0]
        self.assertEqual(ship['ship_type'],70);self.assertEqual(ship['callsign'],'KNOWN');self.assertEqual(ship['name'],'NEW NAME')
        part_b={'MessageType':'StaticDataReport','MetaData':{'MMSI':123456789,'ShipName':'STALE META'},'Message':{'StaticDataReport':{'Valid':True,'ReportA':{'Valid':False,'Name':'INVALID NAME'},'ReportB':{'Valid':True,'ShipType':52,'CallSign':'NEW CALL'}}}}
        self.store.ingest(dict(normalize(part_b,10003),source="udp:test"));ship=self.store.snapshot('test',10003)[0]
        self.assertEqual(ship['name'],'NEW NAME');self.assertEqual(ship['ship_type'],52);self.assertEqual(ship['callsign'],'NEW CALL')

    def test_vessel_moving_between_harbours_is_not_current_in_previous_harbour(self):
        other=copy.deepcopy(self.store.config['harbours'][0]);other.update(id='other',subscription_bbox=[[7,7],[13,13]],boundary=[[9,9],[9,11],[11,11],[11,9]],anchorage=[[9.5,9.5],[9.5,10.5],[10.5,10.5],[10.5,9.5]])
        self.store.config['harbours'].append(other)
        self.store.ingest(point(10000,lat=2));self.store.ingest(point(10060));self.store.ingest(point(10120))
        self.assertEqual(len(self.store.events('test',0)),1)
        self.store.ingest(point(20000,lat=10,lon=10))
        self.assertEqual(self.store.snapshot('test',20000),[])
        self.assertEqual(len(self.store.snapshot('other',20000)),1)
        self.assertEqual(len(self.store.events('test',0)),1)

    def test_third_harbour_is_derived_from_config(self):
        third=copy.deepcopy(self.store.config['harbours'][0]);third['id']='third';self.store.config['harbours'].append(third)
        self.store.ingest(point(10000));self.assertEqual(len(self.store.snapshot('third',10000)),1)

    def test_database_persists_across_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'test.sqlite');a=Store(path,config());a.ingest(point(10000));a.db.close();b=Store(path,config());self.assertEqual(len(b.snapshot('test',10000)),1);b.db.close()

    def test_maintenance_prunes_without_ingestion(self):
        self.store.ingest(point(10000))
        async def run():
            stop=asyncio.Event();task=asyncio.create_task(maintenance(self.store,stop));await asyncio.sleep(.01);stop.set();await task
        asyncio.run(run());self.assertEqual(self.store.track('123456789',0),[])


class ConfigTests(unittest.TestCase):
    def test_actual_config_loads(self):self.assertEqual(len(load_config(ROOT/'config/harbours.json')['harbours']),2)
    def test_non_finite_and_boolean_coordinates_rejected(self):
        for value in [float('nan'),True]:
            c=config();c['harbours'][0]['center'][0]=value
            with tempfile.NamedTemporaryFile(mode='w',suffix='.json') as file:
                json.dump(c,file);file.flush()
                with self.assertRaises(ValueError):load_config(file.name)


class ConnectionTests(unittest.TestCase):
    def message(self, **changes):
        return dict(dict(type='event', msg_type='PositionReport', source='station:example',
                         license='CC0-1.0', synthesized=False, mmsi=123456789,
                         time=utc(time.time()), lat=0, lon=0,
                         message={'UserID':123456789,'Valid':True,'Sog':2}), **changes)

    def test_allowlist_time_and_malformed_frames(self):
        now = time.time()
        self.assertEqual(observation(self.message(),now)['source'],'station:example')
        self.assertEqual(observation(self.message(source='udp:demo'),now)['speed'],2)
        for args in [dict(source=s) for s in ['aisstream','aishub','new-source','udp:','station:<x>',None]] + [
                dict(synthesized=True),dict(synthesized=None),dict(license='other'),
                dict(time=utc(now-91)),dict(time=utc(now+11)),dict(time="2026-12-19"),
                dict(time=None),dict(mmsi=234567890),dict(lat=True),dict(type='error'),
                dict(msg_type='BaseStationReport'),dict(message={'Valid':False})]:
            with self.subTest(args=args):
                self.assertIsNone(observation(self.message(**args),now))
        c=config()
        c['harbours'][0]['subscription_bbox']=[[-40,-50],[40,50]]
        with self.assertRaises(ValueError):boxes(c)

    def test_connected_without_ack_and_no_key_sent(self):
        store = Store(':memory:',config())
        sent=[]
        async def run():
            stop=asyncio.Event()
            class Socket:
                async def __aenter__(self):return self
                async def __aexit__(self,*args):pass
                async def send(self,value):sent.append(json.loads(value))
                async def recv(sock):
                    if not sent:return '{"type":"welcome","limits":{"area":100}}'
                    stop.set()
                    return json.dumps(self.message())
            with patch('websockets.asyncio.client.connect',return_value=Socket()) as mock:
                await collect(store,stop)
                self.assertEqual(mock.call_args.args,('wss://ais.openwaters.io/v1/stream',))
                self.assertLessEqual(mock.call_args.kwargs['max_size'],262144)
        asyncio.run(run())
        self.assertEqual(sent,[{'type':'subscribe','bbox':[[-3,-3,3,3]],'snapshot':False}])
        self.assertEqual(len(store.snapshot('test',time.time())),1)
        self.assertTrue(store.metadata()['connection']['subscribed'])
        self.assertTrue(store.coverage(time.time())[1]['test']['fresh'])
        self.assertFalse(store.coverage(time.time()+1000)[1]['test']['fresh'])
        store.db.close()

    def test_filtered_traffic_and_silent_socket_both_timeout(self):
        async def test(mode):
            store=Store(':memory:',config())
            self.addCleanup(store.db.close)
            class Socket:
                sent=False
                async def recv(sock):
                    if not sock.sent:return '{"type":"welcome"}'
                    if mode=='silence':await asyncio.sleep(10)
                    return json.dumps(self.message(source='aishub'))
                async def send(sock,value):sock.sent=True
            with self.assertRaises(StreamFailure) as caught:
                await session(Socket(),store,asyncio.Event(),.03)
            self.assertEqual(caught.exception.code,'silent_feed')
            self.assertIsNone(store.coverage(time.time())[0])
        for mode in ('silence','filtered'):asyncio.run(test(mode))

    def test_redacted_failures_and_reconnect(self):
        for exception,expected in [(StreamFailure('subscription_rejected'),'subscription_rejected'),
                (OSError('sensitive response'),'network_error'),(TimeoutError('sensitive response'),'connection_timeout'),
                (RuntimeError('sensitive response'),'collector_error')]:
            code,reason=stream_failure_reason(exception)
            self.assertEqual(code,expected)
            self.assertNotIn('sensitive',reason)
        async def run():
            store=Store(':memory:',config())
            stop=asyncio.Event()
            class Socket:
                sent=False
                async def __aenter__(self):return self
                async def __aexit__(self,*args):pass
                async def recv(sock):
                    if not sock.sent:return '{"type":"welcome"}'
                    stop.set()
                    return '{"type":"error","message":"sensitive response"}'
                async def send(sock,val):sock.sent=True
            with patch('websockets.asyncio.client.connect',return_value=Socket()):
                await collect(store, stop)
            state=store.metadata()['connection']
            self.assertEqual(state['reason_code'],'subscription_rejected')
            self.assertNotIn('sensitive',json.dumps(state))
            store.db.close()
        asyncio.run(run())

    def test_never_serve_legacy_database(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            path=str(Path(directory)/'legacy.sqlite')
            old=sqlite3.connect(path)
            old.execute("CREATE TABLE ships (mmsi TEXT PRIMARY KEY)")
            old.close()
            with self.assertRaises(ValueError):Store(path,config())
            self.assertEqual(Path(path).stat().st_size>0,True)


class APITests(unittest.TestCase):
    def setUp(self):
        self.store=Store(':memory:',config());self.store.meta('configured',False)
        self.server=BoundedHTTPServer(('127.0.0.1',0),handler_factory(self.store,{'https://coolcode.ca'},ROOT/'web'))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.server.server_address[1])
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.store.db.close()
    def fetch(self,path,origin=None):return urlopen(Request(self.base+path,headers={'Origin':origin} if origin else {}),timeout=3)
    def test_health_is_honest_without_key(self):
        with self.fetch('/api/v1/health') as r:
            data=json.load(r);self.assertEqual(data['service'],'ok');self.assertFalse(data['configured']);self.assertFalse(data['observations_fresh'])
    def test_source_and_open_database(self):
        stamp=time.time()
        self.assertFalse(self.store.ingest(dict(point(stamp),source="aishub")))
        for i in range(501):
            self.store.ingest(dict(point(stamp),mmsi=str(123456789+i)))
        with self.fetch('/api/v1/licence') as response:
            self.assertIn('odbl/1-0',json.load(response)['licence'])
        with self.fetch('/api/v1/database') as response:
            out=json.load(response)
        self.assertEqual(len(out['records']),500)
        self.assertEqual(out['source'],'Open Waters AIS')
        self.assertEqual(set(out['tables']),{'ships','positions','states','events'})
        with self.fetch(out['next']) as response:
            self.assertEqual(len(json.load(response)['records']),1)
        for table in ['ships','positions','states']:
            with self.fetch(out['tables'][table]) as response:
                self.assertTrue(all(row['source']=='station:example' for row in json.load(response)['records']))
        for query in ['?table=metadata','?after=-1','?after=9000000000000000000000']:
            with self.assertRaises(HTTPError):self.fetch('/api/v1/database'+query)

    def test_cors_allows_only_configured_origin(self):
        with self.fetch('/api/v1/health','https://coolcode.ca') as r:self.assertEqual(r.headers['Access-Control-Allow-Origin'],'https://coolcode.ca')
        with self.assertRaises(HTTPError) as error:self.fetch('/api/v1/health','https://evil.example')
        self.assertEqual(error.exception.code,403)
    def test_bad_query_and_traversal(self):
        for path in ['/api/v1/track?mmsi=1','/api/v1/events?hours=999999','/api/v1/ships?harbour=missing','/api/v1/ships?harbour=test&harbour=test']:
            with self.assertRaises(HTTPError) as error:self.fetch(path)
            self.assertEqual(error.exception.code,400)
        for path in ['/.env','/../README.md','/config/harbours.json','/collector/app.py']:
            with self.assertRaises(HTTPError) as error:self.fetch(path)
            self.assertEqual(error.exception.code,404)


if __name__=='__main__':unittest.main()
