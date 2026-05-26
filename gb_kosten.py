"""Kostenteller voor de opleidingsdag-2 notebook. Importeren, niet zelf bouwen."""
from __future__ import annotations
import json
from pathlib import Path

# Prijzen per 1M tokens (gpt-5.5).
PRICE_IN = 5.00
PRICE_CACHED = 0.50
PRICE_OUT = 30.00

SPEND_FILE = Path("gb_spend.json")  # in Colab: /content/gb_spend.json

# Richtbudget per oefening + harde dag-limiet (gedeelde key).
CEILINGS = {"ex1": 1.0, "ex2": 2.0, "ex3": 3.0, "capstone": 10.0, "bonus": 10.0}
DAG_CAP = 10.0


class BudgetOverschreden(RuntimeError):
    pass


class CostTracker:
    def __init__(self, path: Path = SPEND_FILE):
        self.path = path
        self.state = {"dag_totaal": 0.0, "per_oefening": {}}
        if path.exists():
            try:
                self.state = json.loads(path.read_text())
            except Exception:
                pass

    def _save(self):
        self.path.write_text(json.dumps(self.state, indent=2))

    @staticmethod
    def kosten(input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
        niet_cached = max(input_tokens - cached_tokens, 0)
        return (niet_cached * PRICE_IN + cached_tokens * PRICE_CACHED + output_tokens * PRICE_OUT) / 1e6

    def record_usage(self, oefening: str, usage) -> float:
        inp = usage.input_tokens or 0
        out = usage.output_tokens or 0
        cached = getattr(usage, "cache_read_tokens", 0) or 0
        return self.record(oefening, inp, cached, out)

    def record(self, oefening: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
        c = self.kosten(input_tokens, cached_tokens, output_tokens)
        self.state["dag_totaal"] += c
        self.state["per_oefening"][oefening] = self.state["per_oefening"].get(oefening, 0.0) + c
        self._save()
        oef_tot = self.state["per_oefening"][oefening]
        plafond = CEILINGS.get(oefening, DAG_CAP)
        print(
            f"  call ${c:.4f}  |  {oefening} ${oef_tot:.4f}/${plafond:.0f}"
            f"  |  dag ${self.state['dag_totaal']:.4f}/${DAG_CAP:.0f}"
            f"  (in={input_tokens} cached={cached_tokens} out={output_tokens})"
        )
        # Harde dag-limiet (gedeelde key): altijd, niet via de flag te omzeilen.
        if self.state["dag_totaal"] >= DAG_CAP:
            raise BudgetOverschreden(
                f"HARDE DAG-STOP: dagtotaal ${self.state['dag_totaal']:.2f} >= ${DAG_CAP:.0f}. "
                f"Dit is de limiet voor de gedeelde key. Stop hier."
            )
        # Per-oefening richtbudget: hard, maar bewust te omzeilen (zie setup-cel).
        if getattr(self, "gate_per_oefening", False) and oef_tot >= plafond:
            raise BudgetOverschreden(
                f"Over het richtbudget voor '{oefening}' (${oef_tot:.2f} van ${plafond:.0f}). "
                f"Verder tunen kost vooral geld; ga door naar de volgende opdracht. "
                f"Wil je hier toch blijven tunen? Comment in de setup-cel de regel "
                f"'tracker.gate_per_oefening = True' uit en draai opnieuw."
            )
        return c


tracker = CostTracker()

# een oefening-richtbudget wilt blijven tunen. (De dag-limiet van $10 blijft


async def run_tracked(agent: Agent, oefening: str, prompt: str, **kw):
    """Draai agent.run en registreer de kosten."""
    result = await agent.run(prompt, **kw)
    tracker.record_usage(oefening, result.usage)
    return result
