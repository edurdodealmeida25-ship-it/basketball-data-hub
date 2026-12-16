"""One durable reservation per market window. Fixtures only, no HTTP client."""
import hashlib
import json
from datetime import timedelta

import sim


def collect(store, run_id, window, clock, fixture, maximum=50):
    if type(maximum) is not int or not 1 <= maximum <= 400:
        raise ValueError('Lote inválido')
    if not window or not str(run_id).isdigit():
        raise ValueError('Identificação inválida')
    start = sim.stamp(clock())
    kind, mode = 'mercados_site', 'T60'
    # Match the single-call Gate key for the initial event query.
    key = hashlib.sha256(json.dumps([kind, mode, window+'/events']).encode()).hexdigest()
    run = str(run_id)

    def reserve(rows, journal):
        if key in journal:
            raise RuntimeError('Janela já reservada')
        day = month = site = 0
        for row in rows:
            when = sim.stamp(row['fetched_at_utc'])
            if when > start:
                raise ValueError('Relógio inconsistente')
            n = int(row['credits'])
            if when.date() == start.date():
                day += n
                if row['kind'].startswith('mercados_'):
                    site += n
            if start - when < timedelta(days=30):
                month += n
        if maximum > min(600-day, 40000-month, 400-site):
            raise RuntimeError('Saldo insuficiente para o lote')
        journal[key] = dict(index=len(rows), run=run, state='pending', reserved=maximum)
        rows.append(dict(zip(sim.FIELDS, [start.isoformat(timespec='microseconds'), run,
                                          mode, kind, maximum, 0, 0, 0])))

    store.change(reserve)
    calls = []
    last = start

    class Ticket:
        def request(self, name, now, fetch):
            nonlocal last
            instant = sim.stamp(now)
            if instant < last or instant.date() != start.date():
                raise RuntimeError('Janela UTC encerrada')
            if len(calls) >= maximum or name in calls:
                raise RuntimeError('Chamada fora da reserva')
            calls.append(name)
            last = instant
            return fetch()

    # Any exception leaves the full reservation pending. Never retry a paid call
    # inside a Git conflict loop.
    games = sim.collect(Ticket(), window, clock, fixture, maximum)

    def settle(rows, journal):
        item = journal[key]
        if (item['run'], item['state'], item['reserved']) != (run, 'pending', maximum):
            raise RuntimeError('Reserva divergente')
        row = rows[item['index']]
        if row['kind'] != kind or row['mode'] != mode:
            raise RuntimeError('Origem divergente')
        row.update(credits=len(calls), games_requested=len(games), events_found=len(games),
                   fetched_at_utc=last.isoformat(timespec='microseconds'))
        item.update(state='response', used=len(calls))

    store.change(settle)
    return games
