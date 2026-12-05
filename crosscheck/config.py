"""Load settings from crosscheck.toml (the single config file) and .env (API keys)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # dotenv is optional
    pass


@dataclass
class Config:
    generator: str = "openrouter/meta-llama/llama-3.1-8b-instruct"
    verifier: str | list = "openrouter/google/gemini-3.5-flash"  # one model, or a list to vote
    big_model: str = "openrouter/anthropic/claude-sonnet-5.5"  # benchmark's third bar only
    escalate_to: str = ""           # stronger model used ONLY if the cheap one can't get verified
    escalate_rounds: int = 1
    max_rounds: int = 3             # repair attempts after the first try
    num_tests: int = 8              # how many adversarial tests to ask for
    sandbox: str = "auto"           # auto | docker | subprocess
    timeout: int = 20               # seconds per sandbox run
    memory_mb: int = 256            # docker only
    temperature: float = 0.2
    extra: dict = field(default_factory=dict)

    @property
    def verifiers(self) -> list[str]:
        """verifier may be one model, "a, b" or a TOML list."""
        v = self.verifier
        items = v if isinstance(v, list) else str(v).split(",")
        return [m.strip() for m in items if m and m.strip()]


def load_config(path: str | Path = "crosscheck.toml", **overrides) -> Config:
    cfg = Config()
    p = Path(path)
    if p.exists():
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        flat: dict = {}
        for section in data.values():
            if isinstance(section, dict):
                flat.update(section)
        for k, v in flat.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
            else:
                cfg.extra[k] = v
    for k, v in overrides.items():
        if v is not None:
            setattr(cfg, k, v)
    return cfg
