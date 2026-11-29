import argparse, html, json
from pathlib import Path
import pandas as pd
import requests

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--root',default='runs')
    a.add_argument('--players',required=True)
    a.add_argument('--fixtures',required=True)
    z=a.parse_args(); root=Path(z.root)
    q=pd.read_csv(root/'challenger/challenger.csv',dtype={'game_id':str})
    p=pd.read_parquet(z.players)
    p['player_id']=pd.to_numeric(p.player_id).astype('int64')
    q['player_id']=pd.to_numeric(q.player_id).astype('int64')
    names={}
    source='unavailable'
    # Only map names using exact NBA IDs, never fuzzy name matching.
    for c in ('player_name','player_name_full','full_name','display_name'):
        if c in p.columns:
            h=p.dropna(subset=[c]).sort_values('game_date').drop_duplicates('player_id',keep='last')
            names=h.set_index('player_id')[c].astype(str).to_dict()
            source='historical column '+c
            break
    if not names:
        try:
            r=requests.get('https://raw.githubusercontent.com/swar/nba_api/master/src/nba_api/stats/library/data.py',timeout=20)
            r.raise_for_status()
            import ast
            tree=ast.parse(r.text)
            for node in tree.body:
                if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='players' for t in node.targets):
                    rows=ast.literal_eval(node.value)
                    names={int(x[0]):str(x[2])+' '+str(x[1]) for x in rows if len(x)>=3}
                    source='nba_api static player registry'
                    break
        except Exception as e:
            print('Name registry unavailable:',str(e))
    q['player_name']=q.player_id.map(names)
    q['name_verified']=q.player_name.notna()
    q['player_name']=q.player_name.fillna(q.player_id.map(lambda x:f'ID {x}'))
    q['availability']='unverified'
    q.to_csv(root/'challenger/enriched.csv',index=False)
    f=pd.read_csv(z.fixtures,dtype={'game_id':str})
    m=json.loads((root/'challenger/manifest.json').read_text())
    aliases=dict(zip(range(1610612737,1610612767),'ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA'.split()))
    def alias(x):return aliases.get(int(x),str(x))
    parts=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BDH diário</title><style>body{font:16px system-ui;max-width:1100px;margin:auto;padding:16px;color:#17283b}details{border:1px solid #ccd5df;padding:12px;margin:12px 0;border-radius:8px}summary{font-weight:bold;cursor:pointer}section{overflow:auto}table{border-collapse:collapse;font-size:13px}td,th{padding:7px;border-bottom:1px solid #ddd;text-align:right;white-space:nowrap}td:first-child{text-align:left}</style>']
    parts.append('<h1>Basketball Data Hub — '+html.escape(m['target_date'])+'</h1>')
    parts.append('<p>Experimental. Disponibilidade não confirmada; não há probabilidades calibradas. Histórico comparável é descritivo. Fonte nominal: '+html.escape(source)+'</p>')
    cols=['player_name','metric','baseline','challenger','delta','role_games','role_supported','season_mean','L5','L10','direct_n','direct_mean','similar_n','similar_mean','minutes_L5','minutes_L10']
    for g in f.itertuples():
        parts.append(f'<details><summary>{alias(g.away_team_id)} @ {alias(g.home_team_id)}</summary>')
        for tid in (g.away_team_id,g.home_team_id):
            h=q[(q.game_id==g.game_id)&(q.team_id==tid)]
            parts.append('<h3>'+alias(tid)+'</h3><section>'+h[cols].to_html(index=False,float_format=lambda x:f'{x:.2f}',escape=True)+'</section>')
        parts.append('</details>')
    parts.append('</html>')
    (root/'daily.html').write_text(''.join(parts),encoding='utf-8')
    meta={'players':int(q.player_id.nunique()),'named_players':int(q[q.name_verified].player_id.nunique()),'name_source':source,'availability':'unverified','games':len(f)}
    (root/'report_manifest.json').write_text(json.dumps(meta,indent=2))
    print(json.dumps(meta))
if __name__=='__main__':main()
