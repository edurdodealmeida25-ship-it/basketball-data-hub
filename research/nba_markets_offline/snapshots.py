"""Normalize NBA responses supplied by a caller. No transport or credentials."""
import math
import sim

COLUMNS = ('bookmaker','bet_type','metric','period','player_name',
           'selection_name','side','line','market_key')


def event(raw):
    eid = str(raw['event_id'])
    start = raw['start_time']
    if (raw['sport'] != 'basketball' or raw['league'] != 'NBA' or
            not eid.isascii() or not eid.isdecimal() or type(start) is not int):
        raise ValueError('Evento inválido')
    name = raw['away_team'] + ' @ ' + raw['home_team']
    if not raw['away_team'] or not raw['home_team'] or len(name) >= 200:
        raise ValueError('Times inválidos')
    return dict(id=eid, start=start, name=name)


def page(eid, data, at):
    sim.stamp(at)
    if (str(data['event_id']) != eid or type(data['complete']) is not bool
            or not isinstance(data['items'], list)):
        raise ValueError('Página inválida')
    stale = data.get('stale_bookmakers') or []
    if not isinstance(stale, list) or not all(isinstance(x,str) for x in stale):
        raise ValueError('Casas inválidas')
    stale = set(stale)
    rows = []
    for offer in data['items']:
        if str(offer['event_id']) != eid:
            raise ValueError('Oferta de outro evento')
        price = offer.get('odds')
        if offer.get('is_available') is False or price in (None,''):
            continue
        if isinstance(price,bool) or not math.isfinite(float(price)) or float(price)<=0:
            raise ValueError('Preço inválido')
        fields = []
        for col in COLUMNS:
            value = offer.get(col)
            if value is None:
                value = ''
            if type(value) not in (str,int,float) or len(str(value)) >= 1024:
                raise ValueError('Campo inválido')
            fields.append(str(value))
        if not fields[0]:
            raise ValueError('Casa ausente')
        rows.append(fields+[float(price),fields[0] in stale,at])
    cursor = data.get('next_cursor')
    if not data['complete'] and (not isinstance(cursor,str) or not cursor):
        raise ValueError('Cursor ausente')
    return dict(items=rows,complete=data['complete'],next_cursor=cursor,captured_at=at)


def adapt(fetch, clock):
    def normalized(path, cursor):
        response = fetch(path, cursor)
        if path == 'events':
            return dict(items=[event(e) for e in response['items']])
        return page(path.split('/')[0], response, clock())
    return normalized


def convert(records):
    games, cursors = {}, {}
    for record in records:
        info = event(record['event'])
        eid = info['id']
        at = record['at']
        if eid not in games:
            games[eid] = dict(info,first=at,at=at,rows=[],complete=False)
            cursors[eid] = set()
        game = games[eid]
        if (game['complete'] or game['start'] != info['start'] or game['name'] != info['name']
                or sim.stamp(at) < sim.stamp(game['at']) or len(cursors[eid]) >= 85):
            raise ValueError('Sequência inválida')
        part = page(eid, record['data'], at)
        if not part['complete']:
            cursor = part['next_cursor']
            if cursor in cursors[eid]:
                raise ValueError('Cursor repetido')
            cursors[eid].add(cursor)
        game['rows'].extend(part['items'])
        game.update(at=at,complete=part['complete'])
    if not 1 <= len(games) <= 20 or any(not g['complete'] or not 0<len(g['rows'])<=300000
                                        for g in games.values()):
        raise ValueError('Rodada incompleta')
    return list(games.values())
