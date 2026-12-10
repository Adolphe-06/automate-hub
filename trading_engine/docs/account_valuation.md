# Valorisation prudente du compte

Le module account_valuation additionne les soldes libres et verrouillés et les
convertit dans une devise de référence (USDT par défaut) à partir de prix
explicitement fournis.

Règles de sécurité :
- USDT est valorisé à 1 USDT ; aucune parité implicite n'est accordée à USDC,
  BUSD, aux actifs enveloppés ou à un autre stablecoin.
- Chaque actif non nul doit disposer d'un prix explicite en devise de référence.
- Un actif non valorisé, un prix invalide, un solde mal formé ou un doublon rend
  la valorisation incomplète ; aucun total partiel n'est retourné.
- Les calculs utilisent Decimal, pas des flottants binaires.
- Le résultat ne calcule pas le PnL journalier et ne suffit donc pas à autoriser
  une proposition BUY.

L'historique myTrades de Binance est demandé par symbole. Il ne suffit pas à
reconstituer le PnL global si toutes les paires détenues et toutes les opérations
ne sont pas couvertes. Tant qu'une comptabilité complète des transactions,
commissions, transferts et variations de valorisation n'est pas disponible,
daily_pnl_quote doit rester indisponible et le contrôle d'achat doit rester
bloqué.
