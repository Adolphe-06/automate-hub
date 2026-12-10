# Persistance et synchronisation de l'historique Spot

`exchange.trade_history_store.SpotTradeHistoryStore` stocke localement les
transactions normalisées et un curseur de reprise par symbole dans SQLite.
`exchange.sync_trade_history.sync_known_symbol_trade_history` relie ensuite
le client Binance en lecture seule, l'importeur borné et ce stockage.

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
- Le coordinateur relit le checkpoint avant chaque synchronisation : une
  deuxième exécution reprend au prochain identifiant et ne duplique pas les fills.
- Chaque symbole est validé et commis indépendamment. Un échec sur une paire
  n'annule pas les paires déjà synchronisées avec succès.
- Les erreurs renvoyées dans le rapport sont des codes génériques ; le texte
  brut d'une exception fournisseur ou base de données n'est pas exposé.
- Les symboles sans checkpoint initialisé échouent sans appel Binance.

## Utilisation

Le point de départ doit être fiable et connu. Ne pas initialiser arbitrairement
à zéro en prétendant avoir toute l'histoire : le compte peut avoir des
transactions antérieures au curseur.

```python
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.exchange.sync_trade_history import sync_known_symbol_trade_history

store = SpotTradeHistoryStore("data/spot_history.sqlite")
store.initialize_symbol("BTCUSDT", trusted_starting_trade_id)

report = sync_known_symbol_trade_history(
    client, store, ["BTCUSDT"]
)
print(report.complete_for_requested_symbols)
```

`complete_for_requested_symbols` signifie uniquement que les symboles
explicitement demandés ont été importés depuis leurs curseurs enregistrés.
Les champs `account_wide_symbol_coverage_complete` et
`account_wide_ledger_complete` restent toujours faux dans cette étape.

La persistance ne prouve pas que le premier identifiant fourni est le premier
trade historique. Elle ne découvre pas les paires disparues des soldes actuels
et n'importe pas les dépôts, retraits, transferts, récompenses ou conversions.
Elle ne peut donc pas certifier un ledger complet ni un PnL quotidien complet.
Le fichier SQLite doit être sauvegardé et protégé comme donnée financière privée.
