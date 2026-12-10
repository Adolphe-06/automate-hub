# Persistance de l'historique Spot

`exchange.trade_history_store.SpotTradeHistoryStore` stocke localement les
transactions normalisées et un curseur de reprise par symbole dans SQLite.

## Garanties

- Le curseur initial est fourni par l'appelant et n'est jamais deviné.
- Un checkpoint existant n'est jamais écrasé par une initialisation ultérieure.
- Chaque écriture vérifie le checkpoint attendu (compare-and-swap) pour éviter
  deux synchronisations concurrentes sur le même symbole.
- Les transactions sont identifiées par la clé unique `(symbol, trade_id)`.
- Les montants décimaux sont stockés sous forme de chaînes décimales exactes.
- Les frais gardent leur `commission_asset` d'origine.
- Les transactions et le nouveau checkpoint sont écrits dans la même transaction
  SQLite : en cas d'erreur, tout est annulé.
- Un import incomplet ne peut jamais avancer le checkpoint.
- Un identifiant déjà présent avec un contenu différent déclenche un conflit.
- Un replay n'est accepté que si le checkpoint attendu correspond à l'état
  actuel ; aucun rewind silencieux n'est autorisé.

## Utilisation

```python
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore

store = SpotTradeHistoryStore("data/spot_history.sqlite")
next_id = store.initialize_symbol("BTCUSDT", trusted_starting_trade_id)
# Passer next_id à l'importateur, puis persister le résultat complet :
committed = store.commit_import_batch(batch)
```

La persistance ne prouve pas que le premier identifiant fourni est le premier
trade historique. Elle ne découvre pas les paires disparues des soldes actuels
et n'importe pas les dépôts, retraits, transferts, récompenses ou conversions.
Elle ne peut donc pas certifier un ledger complet ni un PnL quotidien complet.
Le fichier SQLite doit être sauvegardé et protégé comme donnée financière privée.
