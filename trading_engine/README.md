# Trading Engine — fondation de recherche

Moteur expérimental de recherche et d'évaluation, limité à **Binance Spot Demo**
pour la première phase. Il n'est pas un bot de trading réel et ne promet aucun
rendement.

## Sécurité non négociable

- Aucun ordre d'achat ou de vente n'est implémenté.
- Aucun endpoint Futures ou Binance réel n'est autorisé par la configuration.
- Les données de marché publiques peuvent être lues sans clé API.
- La lecture du compte nécessite des clés API Demo, conservées uniquement dans
  l'environnement local ou les secrets du service d'hébergement.
- Ne jamais partager une clé ou un secret dans un message, un ticket ou le dépôt.
- La configuration force `trading_enabled=False`, même si une variable
  d'environnement indique le contraire.
- Les verdicts critiques, les données invalides ou les objections non résolues
  doivent conduire à `WAIT`.

## Architecture

- `config.py` : configuration et verrouillage Demo.
- `exchange/binance_spot.py` : lectures publiques, lecture signée des soldes Spot Demo, historique des transactions par paire et pagination bornée par identifiants de transaction. La pagination exige un identifiant de départ connu, refuse les doublons/retours désordonnés et échoue si le plafond est dépassé. Elle ne découvre pas le premier identifiant historique et ne prouve pas la couverture de toutes les paires du compte. Les lectures privées n'exposent pas les clés/signatures dans les erreurs.
- `market_data.py` et `market_quality.py` : parsing strict et contrôle de fraîcheur, ordre chronologique, doublons et trous de données.
- `indicators.py` : calcul local et reproductible des EMA, RSI, ATR, volumes relatifs et rendements à partir de chandeliers clôturés.
- `agents/debate.py` et `agents/orchestrator.py` : protocole de débat contradictoire à huit rôles, révisions, votes, veto du Risk Guardian et verdict auditable.
- `agents/llm_adapter.py` : adaptateur compatible OpenAI, routage par rôle, budget partagé et validation JSON. Aucun fournisseur n'est appelé tant que les clés et modèles ne sont pas configurés.
- `audit_store.py` : journal SQLite local des propositions, critiques, révisions, votes, veto et verdicts, avec masquage des champs sensibles.
- `research_cycle.py` : récupération historique bornée, contrôle qualité, débat complet à huit rôles et archivage du verdict.
- `forward_evaluation.py` : évaluation différée d'un verdict quand les chandeliers futurs sont disponibles, sans fuite de données.
- `risk.py` : contrôles déterministes de taille de position et de perte.
- `trade_ledger.py` : normalisation stricte des transactions Spot en Decimal, avec conservation de la devise de commission ; aucune conversion implicite des frais n'est effectuée.
- `ledger.py`, `ledger_evidence.py` et `account_activity_capabilities.py` : contrat de couverture, registre explicite des capacités API et assemblage fail-closed. Une catégorie ne compte que si sa capacité est vérifiée sur Demo et si les preuves couvrent l'intervalle exact, toutes les pages et l'inventaire historique des paires.
- `account_activity.py` : format canonique des mouvements de compte, normalisation Decimal, conservation des événements inconnus et blocage du rapprochement en présence d'activités non classifiées. Ce module ne suppose pas le format des réponses SAPI et n'appelle aucun endpoint.\n- `account_activity_store.py` : persistance SQLite transactionnelle des pages de mouvements, curseurs opaques de reprise, précision Decimal, idempotence et détection des conflits d'identifiants d'événement.\n- `account_activity_sync.py` : coordinateur de synchronisation générique par pages, reprise au curseur sauvegardé, plafond de pages et signalement explicite des intervalles incomplets.
- `exchange/trade_import.py` : import borné par paire depuis des identifiants de départ connus, suivi des échecs et couverture explicitement incomplète au niveau du compte.
- `exchange/trade_history_store.py` : persistance SQLite des transactions et checkpoints par paire, écriture atomique, reprise et détection des conflits.
- `exchange/sync_trade_history.py` : synchronisation incrémentale depuis les checkpoints enregistrés ; chaque paire avance uniquement après import et persistance réussis.
- `symbol_discovery.py` : découverte des paires Spot/USDT actives pour les actifs actuellement détenus ; ne prétend pas retrouver les paires historiques déjà entièrement vendues.
- `account_valuation.py` : valorisation conservatrice des soldes libres et verrouillés en USDT ; tout actif sans prix vérifié rend le total indisponible.
- `backtest.py` : simulation historique long-only avec frais et glissement.
- `decision_evaluation.py` : mesure des décisions sur des chandeliers futurs non utilisés au moment du verdict.
- `docs/open_source_audit.md` : audit initial des projets open source.
- `docs/agent_debate_protocol.md` : protocole des huit agents.
- `docs/free_model_matrix.md` : profil initial de huit modèles gratuits, routage OpenRouter + Gemini, quotas et précautions de confidentialité.
- `docs/historical_simulation.md`, `docs/decision_evaluation.md` et `docs/daily_pnl_reconciliation.md` : méthodologie de simulation, d'évaluation et de rapprochement financier.

## Les huit rôles du tribunal

1. Market Analyst
2. Bullish Analyst
3. Bearish Analyst
4. Technical Analyst
5. Quant Analyst
6. Devil's Advocate
7. Risk Guardian
8. Chief Judge

Les agents peuvent se contredire et réviser leurs positions. Le Risk Guardian
peut opposer un veto. Un désaccord critique non résolu bloque toute proposition
et impose `WAIT`. Huit rôles ne signifient pas huit modèles indépendants :
cette indépendance dépendra réellement des fournisseurs et modèles configurés.

## Vérification des fournisseurs IA

Après avoir configuré les variables de modèle et les clés privées dans ton
environnement local, installe le paquet puis lance :

```bash
pip install -e .
trading-engine-check-models
```

Ce contrôle effectue une seule requête JSON par agent (huit requêtes au total).
Il vérifie les huit endpoints sans récupérer de données Binance et sans placer
d'ordre. Il consomme donc une partie des quotas gratuits : ne le relance pas
inutilement. Le détail des modèles et les limites connues se trouve dans
`docs/free_model_matrix.md`.

## Installation et tests

Python 3.11 ou supérieur.

```bash
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
pip install -e ".[dev]"
pytest
```

Les tests utilisent des réponses simulées et ne nécessitent ni clé Binance ni
clé de fournisseur IA. Les appels IA réels ne sont pas encore configurés.

## Cycle de recherche actuellement implémenté

Le point d'entrée `research_cycle.run_research_cycle` relie les étapes
suivantes : récupération bornée des chandeliers Spot Demo, contrôle qualité,
construction d'un instantané identique pour les huit rôles, débat complet,
puis archivage SQLite des propositions, critiques, révisions, votes, veto,
verdict et identité des modèles configurés.

Le coordinateur `sync_known_symbol_trade_history` relie aussi la lecture
historique Spot Demo à la base SQLite locale. Il reprend les identifiants
depuis les checkpoints et conserve l'état d'une paire qui échoue. Cette
synchronisation est limitée aux symboles et curseurs déjà connus : elle ne
certifie pas l'intégralité de l'historique du compte.

`build_ledger_reconciliation` assemble les preuves de couverture de chaque
catégorie du registre financier et de l'inventaire historique des paires. Il
exige aussi une capacité explicitement vérifiée sur Demo : les capacités SAPI
non testées restent bloquantes, même si des objets de preuve sont fournis.
Voir `docs/account_activity_capabilities.md` pour l'état des capacités API,
et `docs/account_activity_normalization.md` pour le format canonique des mouvements.
Le protocole
de vérification sans opération de retrait, transfert ou trading.
Une catégorie non prise en charge, non paginée jusqu'au bout, non validée ou
sans preuve sur l'intervalle exact reste incomplète. Aucun PnL journalier
complet ne peut être annoncé tant que toutes les catégories nécessaires ne
sont pas réellement documentées.

`forward_evaluation.evaluate_audited_decision` permet ensuite de comparer un
verdict archivé à des chandeliers futurs, lorsque l'horizon est entièrement
disponible. Le simulateur historique et l'évaluateur différé restent des outils
de recherche : ils ne démontrent pas une rentabilité future.

## Prochaines étapes

1. Faire passer les nouveaux tests et corriger toute régression.
2. Construire un inventaire historique fiable des paires et des curseurs de
   départ sans confondre les actifs détenus aujourd'hui avec tout l'historique.
3. Vérifier la disponibilité des endpoints de mouvements de compte sur Demo
   avant d'étendre le registre aux dépôts, retraits, transferts et conversions.
4. Configurer prudemment les fournisseurs IA gratuits, sans envoyer de clés ni
   de données privées dans les prompts.
5. Mesurer les résultats sur plusieurs régimes de marché et périodes hors
   échantillon.

La phase actuelle reste strictement Demo, sans endpoint réel et sans méthode
de placement d'ordres. La PR reste en brouillon jusqu'à la revue et à la
validation des tests.
