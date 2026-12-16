"""T60 integration with a local Git ledger and a temporary inbox."""
import fcntl
import gzip
import json

import batch
import bridge
import sim


def execute(scheduler, fx, records, date, now, mapping, store, run, clock,
            fixture, folder, maximum=50, inflight=frozenset(), *, vault):
    if vault is None:
        raise ValueError('Cofre obrigatório')
    vault.check()
    if store.protocol != 'file':
        raise ValueError('Somente laboratório local')
    allowed = {}
    for game in fx.itertuples():
        if game.game_id not in mapping:
            continue
        eid = mapping[game.game_id]
        if not isinstance(eid, str) or not eid.isdigit() or eid in allowed:
            raise ValueError('Mapeamento ambíguo')
        allowed[eid] = int(sim.stamp(str(game.start_utc)).timestamp())
    due = bridge.due(scheduler, fx, records, date, now, mapping, inflight)
    if not due:
        return None

    updates = []
    for eid in due:
        def selected(path, cursor):
            page = fixture(path, cursor)
            if path != 'events':
                return page
            matches = [e for e in page['items'] if e['id'] == eid]
            if len(matches) != 1 or matches[0]['start'] != allowed[eid]:
                raise ValueError('Evento ausente ou divergente')
            return dict(items=matches)

        window = f'{date}-T60-{eid}'
        games = batch.collect(store, run, window, clock, selected, maximum, vault=vault)
        if len(games) != 1 or games[0]['id'] != eid:
            raise ValueError('Lote sem o jogo programado')
        updates.extend(games)

    return deliver(folder, allowed, updates)


def deliver(folder, allowed, updates):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/'.t60.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        target = folder/'nba-markets.json.gz'
        old = []
        if target.exists():
            with gzip.open(target) as src:
                old = json.load(src)
        return bridge.stage(old, updates, folder, allowed)


def retry(store, date, ids, allowed, folder, clock, *, vault):
    """Read settled local batches without a provider callback or scheduler."""
    updates = []
    for eid in ids:
        games = batch.collect(store, 0, f'{date}-T60-{eid}', clock, None,
                              vault=vault, replay_only=True)
        if len(games) != 1 or games[0]['id'] != eid:
            raise ValueError('Evento divergente')
        updates.extend(games)
    return deliver(folder, allowed, updates)
