#!/usr/bin/env python3
"""
ElevenLabs Conversational AI Voice Agent for gvcrypto.

Starts a real-time voice session with the Personal Voice Assistant agent.
Fetches the latest ETH/USDT data and injects it as context so the agent
can answer questions about current price, indicators, and alerts.

Usage:
    ELEVENLABS_API_KEY=<key> python voice_agent.py

Or set elevenlabs_api_key in config.json and run without the env var.
"""

import json
import os
import signal
import sys

from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation
from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

from main import (
    calculate_rsi,
    calculate_sma,
    calculate_volatility,
    get_1h_high_low,
    get_candles,
    get_eth_ticker,
    load_config,
    rsi_label,
)

AGENT_ID = "agent_1401kp9qm0qpfvdazxqcpe1193sb"


def _build_context() -> str:
    """Fetch live ETH data and return a brief context string for the agent."""
    ticker = get_eth_ticker()
    if ticker is None:
        return "Live ETH/USDT data is currently unavailable."

    last_price = float(ticker.get("lastPrice", 0))
    fair_price = float(ticker.get("fairPrice", 0))

    closes_1m = get_candles("ETH_USDT", "Min1", 150)
    closes_5m = get_candles("ETH_USDT", "Min5", 150)
    hl_1h = get_1h_high_low("ETH_USDT")
    high_1h, low_1h = hl_1h if hl_1h else (None, None)

    sma_1m = calculate_sma(closes_1m, 150) if closes_1m else None
    rsi_1m = calculate_rsi(closes_1m, 14) if closes_1m else None
    sma_5m = calculate_sma(closes_5m, 150) if closes_5m else None
    rsi_5m = calculate_rsi(closes_5m, 14) if closes_5m else None

    volatility = None
    if high_1h and low_1h and last_price:
        volatility = calculate_volatility(high_1h, low_1h, last_price)

    lines = [
        "Current ETH/USDT market data (MEXC Futures):",
        f"  Last price : ${last_price:,.2f}",
        f"  Fair price : ${fair_price:,.2f}",
    ]

    if high_1h and low_1h:
        lines.append(f"  1h high    : ${high_1h:,.2f}")
        lines.append(f"  1h low     : ${low_1h:,.2f}")
    if volatility is not None:
        level = "Low" if volatility < 0.5 else "Moderate" if volatility < 1.5 else "High"
        lines.append(f"  1h volatility: {volatility:.4f}% ({level})")

    if sma_1m is not None:
        trend = "above" if last_price > sma_1m else "below"
        lines.append(f"  1-min SMA-150: ${sma_1m:,.4f} (price is {trend})")
    if rsi_1m is not None:
        lines.append(f"  1-min RSI-14 : {rsi_1m:.2f} [{rsi_label(rsi_1m)}]")

    if sma_5m is not None:
        trend = "above" if last_price > sma_5m else "below"
        lines.append(f"  5-min SMA-150: ${sma_5m:,.4f} (price is {trend})")
    if rsi_5m is not None:
        lines.append(f"  5-min RSI-14 : {rsi_5m:.2f} [{rsi_label(rsi_5m)}]")

    # Alert status
    if rsi_1m is not None and high_1h and low_1h:
        if last_price > high_1h and rsi_1m > 70:
            lines.append("  ALERT STATUS: BREAKING HIGH — price above 1h high with overbought RSI.")
        elif last_price < low_1h and rsi_1m < 30:
            lines.append("  ALERT STATUS: BREAKING LOW — price below 1h low with oversold RSI.")
        else:
            lines.append("  ALERT STATUS: No active breakout alert.")

    return "\n".join(lines)


def _get_api_key(config: dict) -> str:
    key = os.getenv("ELEVENLABS_API_KEY") or config.get("elevenlabs_api_key", "")
    if not key:
        print(
            "ERROR: ElevenLabs API key not found.\n"
            "  Set ELEVENLABS_API_KEY env var or add 'elevenlabs_api_key' to config.json.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return key


def main() -> None:
    try:
        config = load_config()
    except FileNotFoundError:
        print("config.json not found.", file=sys.stderr)
        raise SystemExit(1)
    except json.JSONDecodeError as e:
        print(f"config.json is malformed: {e}", file=sys.stderr)
        raise SystemExit(1)

    api_key = _get_api_key(config)

    print("Fetching live ETH/USDT data for agent context...")
    context = _build_context()
    print(context)
    print()

    client = ElevenLabs(api_key=api_key)

    conversation = Conversation(
        client,
        agent_id=AGENT_ID,
        requires_auth=True,
        audio_interface=DefaultAudioInterface(),
        callback_agent_response=lambda r: print(f"Agent: {r}"),
        callback_agent_response_correction=lambda orig, corr: print(f"Agent (corrected): {orig} -> {corr}"),
        callback_user_transcript=lambda t: print(f"You:   {t}"),
    )

    print("Starting voice session with Personal Voice Assistant...")
    print("Speak into your microphone. Press Ctrl+C to end the session.\n")

    conversation.start_session()

    # Inject live market data so the agent is aware of current conditions
    conversation.send_contextual_update(context)

    signal.signal(signal.SIGINT, lambda sig, frame: conversation.end_session())

    conversation_id = conversation.wait_for_session_end()
    print(f"\nSession ended. Conversation ID: {conversation_id}")


if __name__ == "__main__":
    main()
