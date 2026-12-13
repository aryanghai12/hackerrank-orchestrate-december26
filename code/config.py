"""Runtime settings: paths, model routing and free-tier limits, all read from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

CODE_DIR = Path(__file__).resolve().parent
REPO_DIR = CODE_DIR.parent

ROLES = ("agent", "prepass", "vlm", "judge")

_DEFAULT_ROUTES = {
    "agent": "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite",
    "prepass": "gemini:gemma-4-31b-it,gemini:gemma-4-26b-a4b-it",
    "vlm": "gemini:gemini-3.1-flash-lite,gemini:gemini-3.5-flash-lite",
    "judge": "groq:openai/gpt-oss-120b,gemini:gemma-4-31b-it",
}
# Free-tier limits read from the AI Studio and Groq consoles on 2026-12-12 (rpm/tpm/rpd); MODEL_LIMITS overrides.
_DEFAULT_LIMITS = (
    "gemini-3.5-flash-lite=15/250000/500;gemini-3.1-flash-lite=15/250000/500;gemma-4-31b-it=30/16000/14400;"
    "gemma-4-26b-a4b-it=30/16000/14400;openai/gpt-oss-120b=30/8000/1000"
)
# Conservative limits for models in neither list: rpm, tpm, rpd.
_FALLBACK_LIMITS = (5, 8_000, 20)


@dataclass(frozen=True)
class ModelRoute:
    provider: str
    model: str

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass(frozen=True)
class ModelLimits:
    rpm: int
    tpm: int
    rpd: int


@dataclass(frozen=True)
class Settings:
    dataset_dir: Path
    cache_dir: Path
    artifacts_dir: Path
    runs_dir: Path
    routes: dict[str, list[ModelRoute]]
    limits: dict[str, ModelLimits]
    temperature: float
    seed: int
    has_key: dict[str, bool] = field(default_factory=dict)

    def limits_for(self, model: str) -> ModelLimits:
        return self.limits.get(model, ModelLimits(*_FALLBACK_LIMITS))


def _parse_routes(spec: str) -> list[ModelRoute]:
    routes = []
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        provider, _, model = item.partition(":")
        routes.append(ModelRoute(provider=provider.strip(), model=model.strip()))
    return routes


def _parse_limits(spec: str) -> dict[str, ModelLimits]:
    limits: dict[str, ModelLimits] = {}
    for item in spec.split(";"):
        if "=" not in item:
            continue
        model, _, values = item.partition("=")
        rpm, tpm, rpd = (int(v) for v in values.split("/"))
        limits[model.strip()] = ModelLimits(rpm=rpm, tpm=tpm, rpd=rpd)
    return limits


def load_settings() -> Settings:
    """Load .env from code/ or the repository root (if present) and build Settings. Key values are never stored."""
    for env_file in (CODE_DIR / ".env", REPO_DIR / ".env"):
        load_dotenv(env_file, override=False)
    dataset_dir = Path(os.environ.get("DATASET_DIR", REPO_DIR / "dataset"))
    routes = {role: _parse_routes(os.environ.get(f"{role.upper()}_MODELS", _DEFAULT_ROUTES[role])) for role in ROLES}
    return Settings(
        dataset_dir=dataset_dir,
        cache_dir=CODE_DIR / ".cache",
        artifacts_dir=CODE_DIR / "artifacts",
        runs_dir=CODE_DIR / "runs",
        routes=routes,
        limits={**_parse_limits(_DEFAULT_LIMITS), **_parse_limits(os.environ.get("MODEL_LIMITS", ""))},
        temperature=float(os.environ.get("LLM_TEMPERATURE", "0")),
        seed=int(os.environ.get("LLM_SEED", "7")),
        has_key={
            "gemini": bool(os.environ.get("GEMINI_API_KEY")),
            "groq": bool(os.environ.get("GROQ_API_KEY")),
        },
    )
