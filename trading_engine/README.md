# Trading Engine — fondation

Moteur de trading expérimental, **Binance Spot Demo uniquement** pour la première phase.

## Principes de sécurité
- Aucun ordre n'est envoyé dans cette fondation.
- Aucun endpoint Futures n'est utilisé.
- Les clés API sont lues depuis l'environnement, jamais depuis le dépôt.
- Ne jamais activer les retraits sur une clé API.
- La configuration de trading reste désactivée par défaut.
- Les tests utilisent des réponses simulées et ne nécessitent aucune clé.

## Architecture initiale
- `config.py` : configuration et garde-fous.
- `exchange/binance_spot.py` : client REST minimal, lecture publique et lecture privée signée.
- Les stratégies, le Risk Guardian, le backtesting et l'exécution seront ajoutés après audit des projets open source retenus.

## Configuration locale
Copier `.env.example` vers `.env`, puis renseigner les variables localement. Ne jamais committer `.env`.

Pour l'instant, ne déployer aucun endpoint privé publiquement. Le client Binance est une brique interne, pas une API web publique.

## Installation et tests
```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```
