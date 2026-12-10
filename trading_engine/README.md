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
- `exchange/binance_spot.py` : lectures publiques, lecture du compte et
  récupération paginée des chandeliers historiques.
- `market_data.py` et `market_quality.py` : parsing strict et contrôle de
  fraîcheur, ordre chronologique, doublons et trous de données.
- `agents/debate.py` et `agents/orchestrator.py` : protocole de débat
  contradictoire à huit rôles, révisions, votes, veto du Risk Guardian et verdict
  auditable.
- `agents/llm_adapter.py` : adaptateur compatible OpenAI, routage par rôle,
  budget partagé et validation JSON. Aucun fournisseur n'est appelé tant que
  les clés et modèles ne sont pas configurés.
- `audit_store.py` : journal SQLite local des propositions, critiques, révisions, votes, veto et verdicts, avec masquage des champs sensibles.
- `research_cycle.py` : récupération historique bornée, contrôle qualité, débat complet à huit rôles et archivage du verdict.
- `forward_evaluation.py` : évaluation différée d'un verdict quand les chandeliers futurs sont disponibles, sans fuite de données.
- `risk.py` : contrôles déterministes de taille de position et de perte.
- `backtest.py` : simulation historique long-only avec frais et glissement.
- `decision_evaluation.py` : mesure des décisions sur des chandeliers futurs
  non utilisés au moment du verdict.
- `docs/open_source_audit.md` : audit initial des projets open source.
- `docs/agent_debate_protocol.md` : protocole des huit agents.
- `docs/historical_simulation.md` et `docs/decision_evaluation.md` :
  méthodologie de simulation et d'évaluation.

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

## Étapes suivantes

Relier les données historiques validées au même instantané de marché pour les
huit agents, enregistrer chaque proposition/critique/révision/vote dans un
journal local, puis évaluer les verdicts sur une période future séparée. Les
résultats doivent être robustes sur plusieurs régimes de marché avant toute
discussion d'exécution. La phase actuelle reste Demo et sans ordres.
