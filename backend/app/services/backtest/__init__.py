"""Rule-based historical backtesting.

data (load bars) -> strategies (target positions) -> engine (simulate trades)
-> metrics (win rate, expectancy, drawdown...) -> report (Markdown text).
runner.run() wires them together; backend/backtest.py is the CLI entry point.
"""
