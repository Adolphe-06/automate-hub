# Importation de l'historique Spot

Le module `exchange.trade_import` orchestre la lecture de l'historique
`myTrades` par symbole, puis passe chaque réponse dans le normaliseur strict
`trade_ledger.normalize_spot_trade_fills`.

## Contrat de sécurité et de couverture

- Chaque symbole doit être fourni explicitement avec un identifiant de transaction
  de départ connu. Le module ne devine jamais le premier identifiant historique.
- Les appels restent en lecture seule et utilisent le client Binance Spot Demo.
- La pagination est bornée par symbole et par page.
- Un échec de lecture ou de validation marque le symbole comme incomplet. Le
  texte arbitraire des exceptions n'est pas recopié, afin d'éviter de divulguer
  une URL signée ou d'autres données sensibles.
- Les commissions restent dans leur actif d'origine. Aucun taux de change
  courant ou implicite n'est utilisé pour les convertir en USDT.
- Les transactions sont triées chronologiquement après import.
- Une importation réussie signifie seulement que les symboles demandés ont été
  lus depuis les identifiants de départ fournis au moment de la requête.
- La couverture de toutes les paires historiques du compte reste toujours
  inconnue/incomplète : les soldes actuels ne révèlent pas les actifs déjà
  entièrement vendus.
- Les dépôts, retraits, transferts, récompenses, conversions et poussières ne
  sont pas importés par ce module. Il ne peut donc jamais certifier un ledger
  de compte complet ni autoriser à lui seul un PnL quotidien complet.

## Exemple d'utilisation

```python
from trading_engine.exchange.trade_import import import_spot_trade_history

# Les identifiants doivent provenir d'un état de synchronisation fiable.
batch = import_spot_trade_history(
    demo_client,
    {"BTCUSDT": known_btc_trade_id, "ETHUSDT": known_eth_trade_id},
    max_trades_per_symbol=5000,
)

print(batch.requested_symbol_history_complete)
print(batch.failed_symbols)
# account_wide_ledger_complete reste False.
```

La documentation officielle Binance indique que `myTrades` exige un symbole,
accepte `fromId` et retourne les transactions à partir de cet identifiant
(inclus), avec un maximum de 1000 enregistrements par page. La disponibilité
effective de ces endpoints sur l'environnement Demo doit être testée avec le
compte Demo ; la documentation REST générale ne garantit pas à elle seule la
prise en charge de chaque endpoint par Demo.
