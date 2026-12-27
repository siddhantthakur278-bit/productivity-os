"""Monthly cost estimate. Edit PRICES and SCENARIOS; prices are list prices seen 2026-12-23, not quotes."""
PRICES = {
    "haiku_in": 0.10, "haiku_out": 0.50,    # USD/M tokens, Claude Haiku 5.5, prompts <=100k
    "sonnet_in": 2.00, "sonnet_out": 10.00, # USD/M tokens, Claude Sonnet 5.6
    "embed": 0.02,          # USD/M tokens, OpenAI text-embedding-3-small
    "tts": 15.00,           # USD/M characters, OpenAI tts-1 (seen in secondary sources)
    "stt": 0.003,           # USD/minute, gpt-4o-mini-transcribe
    "server": 6.49 * 1.18,  # USD, Hetzner CAX11 EU (EUR 5.99 + 0.50 IPv4), ex VAT
    "bot_hour": 0.65,       # USD, Recall.ai recording 0.50 + transcription 0.15
}
#            haiku calls/day (3k in, 500 out), sonnet calls/day (10k in, 2k out),
#            TTS chars/day, STT min/day, embed M tokens/month, servers, bot hours/month
SCENARIOS = {
    "A development": (10, 1, 0, 0, 0.1, 0, 0),
    "B personal":    (100, 10, 4500, 10, 1, 1, 0),
    "C expanded":    (500, 50, 9000, 30, 5, 2, 0),
    "B + meeting bot": (100, 10, 4500, 10, 1, 1, 15),
}


def estimate(haiku, sonnet, chars, minutes, embed, servers, hours, days=30):
    p = PRICES
    return {
        "LLM": days * (haiku * (3000 * p["haiku_in"] + 500 * p["haiku_out"])
                       + sonnet * (10000 * p["sonnet_in"] + 2000 * p["sonnet_out"])) / 1e6,
        "Embeddings": embed * p["embed"],
        "TTS": days * chars * p["tts"] / 1e6,
        "STT": days * minutes * p["stt"],
        "Hosting": servers * p["server"],
        "Meeting bot": hours * p["bot_hour"],
    }


if __name__ == "__main__":
    print("| Scenario | " + " | ".join(estimate(*SCENARIOS["A development"])) + " | Total USD/month |")
    print("|---" * 8 + "|")
    for name, args in SCENARIOS.items():
        e = estimate(*args)
        print(f"| {name} | " + " | ".join(f"{v:.2f}" for v in e.values()) + f" | **{sum(e.values()):.2f}** |")
