# Open-source trading engine audit — 2026-12-10

## Scope and method

This is a first-pass architecture and license audit of the official repositories' current README and LICENSE files, plus official project documentation. It is not a source-code security audit, performance benchmark, or proof of profitability. No external repository code has been copied into this project.

## Findings

| Project | Useful strengths | Cautions | Decision |
|---|---|---|---|
| Freqtrade | Mature Python trading framework; Binance Spot support; dry-run, historical backtesting, strategy optimization, FreqAI adaptive ML, persistence and analysis tools. | GPL-3.0: incorporating or distributing derivative code can impose copyleft obligations. Large framework and dependencies would be excessive for this small first engine. Dry-run is not Binance's sandbox account. | Use as a reference for research discipline, backtesting, strategy evaluation and ML validation. Do not copy code in this milestone. |
| Hummingbot | Modular exchange connectors; standardized order lifecycle; paper-trade connectors; executor concepts; Apache-2.0/MIT ecosystem. | Broad framework oriented partly toward market-making and multi-venue automation. Its current documentation notes that V2 Controllers require a live exchange connection and are not currently supported by paper-trade connectors; avoid assuming every module is compatible with simulated execution. | Strongest architectural reference for future exchange-adapter and execution boundaries. Reuse only after file-level license and dependency review. |
| Jesse | Strategy research, backtesting, parameter optimization, significance testing, Monte Carlo robustness analysis, ML workflow; MIT license. | More research-oriented and a larger framework than needed for the first service. Claims/features must be independently tested against our own data and assumptions. | Borrow validation concepts and test methodology; do not import the whole framework. |
| OctoBot | Modular strategies, exchange integrations, visual interface, paper simulation and backtesting. | GPL-3.0; current README describes a new beta/node mode and warns it is work in progress. | Do not integrate source code into this project for now. Use only as a feature/UX reference. |

## Sources reviewed

- Freqtrade repository and license: https://github.com/freqtrade/freqtrade
- Freqtrade dry-run configuration: https://www.freqtrade.io/en/stable/configuration/
- Freqtrade backtesting: https://www.freqtrade.io/en/latest/backtesting/
- FreqAI overview: https://www.freqtrade.io/en/stable/freqai/
- Hummingbot repository and license: https://github.com/hummingbot/hummingbot
- Hummingbot architecture and documentation: https://hummingbot.org/docs/
- Hummingbot paper trading: https://hummingbot.org/client/global-configs/paper-trade/
- Hummingbot Binance connector: https://hummingbot.org/exchanges/binance/
- Jesse repository and license: https://github.com/jesse-ai/jesse
- Jesse documentation: https://docs.jesse.trade/
- Jesse Monte Carlo analysis: https://docs.jesse.trade/docs/research/monte_carlo
- OctoBot repository and license: https://github.com/Drakkar-Software/OctoBot

## Recommended architecture for automate-hub

1. Keep our own small, understandable Python engine rather than importing an entire bot.
2. Keep the Binance adapter isolated from strategy and risk logic.
3. Make risk checks deterministic and independent from any AI model.
4. Treat any AI/ML forecast as an optional signal, never as authority to submit an order.
5. Separate historical backtesting, paper simulation, Binance Spot Demo account checks, and real trading into distinct modes.
6. Require explicit human approval for every simulated order initially; no live order endpoint is to be added.
7. Record market data, signal inputs, risk decisions, fees/slippage assumptions, and simulated outcomes for reproducibility.
8. Validate with out-of-sample periods, walk-forward testing, fees, spread, slippage, missing candles, API errors, and Monte Carlo stress tests before considering any deployment.

## Immediate decision

Use Hummingbot as the primary architectural reference for modular adapters/execution concepts; Jesse as the reference for statistical validation; Freqtrade as the reference for dry-run/backtesting/ML research discipline. Do not merge code from any of them at this stage. This avoids unnecessary dependencies and license entanglement while we establish a safe, testable core.
