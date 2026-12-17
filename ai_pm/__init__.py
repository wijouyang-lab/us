"""Institutional AI Portfolio Manager (AI-PM) Foundation — Strictly Isolated & Paper/Shadow Only.

Architecture:
  1. context_builder.py : Compresses 12 dashboard telemetry feeds into a low-token, PIT-stamped AI Context Packet.
  2. risk_envelope.py   : 10 unbypassable deterministic compliance guardrails (AI proposes; hard code approves/vetoes).
  3. shadow_pm.py       : Isolated AI Shadow PM with pluggable LLM provider + append-only decision attribution journal.

Global Ironclad Rule:
  NEVER modifies live frozen X16_THERM parameters, signals, or production CSV ledgers.
"""
