"""Keyless Open Waters v1. Accept only recent, original volunteer receptions."""
import asyncio
from datetime import datetime
import json
import math
import re
import time
from .model import normalize, POSITION_TYPES, STATIC_TYPES

SOURCE = 'Open Waters AIS'
ENDPOINT = 'wss://ais.openwaters.io/v1/stream'
CREDIT = 'Contains information from the Open Waters AIS volunteer database, available under the Open Database License (ODbL) 1.0.'
TERMS = {
    'attribution': CREDIT,
    'provider': 'https://openwaters.io/ais/',
    'terms': 'https://openwaters.io/ais/faq/license/',
    'licence': 'https://opendatacommons.org/licenses/odbl/1-0/',
    'database': '/api/v1/database',
    'changes': 'Harbour Now filters volunteer receptions, samples tracks and derives approximate boundary and anchor events. The resulting database is offered under ODbL 1.0. Individual receptions are CC0 1.0. Not for navigation.',
}
SOURCE_ID = re.compile(r'(?:station|udp):[a-zA-Z0-9:.=_+/-]{1,150}')
SILENCE = 300

class StreamFailure(Exception):
    """Only fixed local codes may be passed to the status endpoint."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def boxes(config):
    result = []
    for h in config['harbours']:
        (a, b), (c, d) = h['subscription_bbox']
        if a == c or b == d:
            raise ValueError('Empty subscription area')
        result.append([min(a,c), min(b,d), max(a,c), max(b,d)])
    if not result or sum((n-s)*(e-w) for s,w,n,e in result) > 100:
        raise ValueError('Anonymous Open Waters access allows 100 square degrees in total')
    return result


def observation(event, now):
    if not isinstance(event, dict) or event.get('type') != 'event':
        return None
    source = event.get('source')
    kind = event.get('msg_type')
    if (not isinstance(source, str) or not SOURCE_ID.fullmatch(source)
            or event.get('license') != 'CC0-1.0' or event.get('synthesized') is not False
            or not isinstance(kind, str) or kind not in POSITION_TYPES | STATIC_TYPES):
        return None
    # Only the provider transmission time can advance a position. Static data,
    # old replays and cached coordinates cannot make an area appear current.
    stamp = event.get('time')
    try:
        if not isinstance(stamp, str) or len(stamp)>48:
            return None
        instant = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if instant.tzinfo is None or not -10 <= now-instant.timestamp() <= 90:
            return None
    except (ValueError, OverflowError, OSError):
        return None
    body = event.get('message')
    if not isinstance(body,dict) or body.get('Valid') is False:
        return None
    if str(body.get('UserID',event.get('mmsi'))) != str(event.get('mmsi')):
        return None
    row = normalize({'MessageType':kind, 'Message':{kind:body},
                     'MetaData':{'time_utc':stamp, 'MMSI':event.get('mmsi'),
                                 'latitude':event.get('lat'), 'longitude':event.get('lon')}},now)
    if row:
        row['source'] = source
        row['received_at'] = now
    return row


async def session(socket, store, stop, silence=SILENCE):
    greeting = json.loads(await asyncio.wait_for(socket.recv(), timeout=12))
    if not isinstance(greeting, dict) or greeting.get('type') != 'welcome':
        raise StreamFailure('invalid_confirmation')
    areas = boxes(store.config)
    limit = greeting.get('limits',{}).get('area',100)
    if not isinstance(limit,(int,float)) or not math.isfinite(limit) or sum((n-s)*(e-w) for s,w,n,e in areas)>limit:
        raise StreamFailure('subscription_rejected')
    await socket.send(json.dumps({'type':'subscribe','bbox':areas,'snapshot':False}))
    loop = asyncio.get_running_loop()
    deadline = loop.time()+silence
    subscribed = False
    accepted = 0
    last_save = 0
    while not stop.is_set():
        remaining = deadline-loop.time()
        if remaining <= 0:
            raise StreamFailure('silent_feed')
        try:
            raw = await asyncio.wait_for(socket.recv(), remaining)
        except asyncio.TimeoutError:
            raise StreamFailure('silent_feed') from None
        try:
            event = json.loads(raw)
        except (UnicodeDecodeError, ValueError):
            continue
        if not isinstance(event,dict):
            continue
        if event.get('type') == 'error':
            raise StreamFailure('subscription_rejected')
        if event.get('type') not in ('event','ack'):
            continue
        now = time.time()
        # The live service can start sending events without a separate ack.
        if not subscribed:
            subscribed = True
            store.meta('connection', {'state':'connected','at':now,'subscribed':True})
        row = observation(event, now)
        if not row or not store.ingest(row) or 'position_at' not in row:
            continue
        accepted += 1
        deadline = loop.time()+silence
        if accepted==1 or loop.time()-last_save >= 15:
            store.meta('session_observations',accepted)
            last_save = loop.time()
