"""Builds a router for one job from `models.toml`, the run mode and the environment.

A model is left out, with a note saying why, when its key or model name is not
set, when the mode excludes it, or when it can cost money and `allow_paid` is
off. Notes name environment variables, never their values.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from doclens.core.interfaces import Capabilities, ChatModel
from doclens.core.llm.ledger import UsageLedger
from doclens.core.llm.router import Limits, Router
from doclens.providers.cloud.openai_compat import OpenAICompatChat
from doclens.providers.local.ollama import OllamaChat

DEFAULT_FILE = Path(__file__).with_name("models.toml")
Mode = Literal["cloud", "local", "hybrid"]
MODES: tuple[Mode, ...] = ("cloud", "local", "hybrid")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    kind: Literal["openai", "ollama"]
    base_url: str
    key_env: str | None = None
    free_suffix: str | None = None
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def local(self) -> bool:
        return self.kind == "ollama"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    provider: str
    model: str | None
    model_env: str | None
    strict_schema: bool
    context_tokens: int
    paid: bool
    limits: Limits
    options: dict[str, Any]


@dataclass(frozen=True)
class ModelConfig:
    mode: Mode
    allow_paid: bool
    max_wait: float
    max_retries: int
    providers: dict[str, ProviderSpec]
    models: dict[str, ModelSpec]
    chains: dict[str, list[str]]


def config_path(env: Mapping[str, str] = os.environ) -> Path:
    return Path(env["DOCLENS_MODELS"]) if env.get("DOCLENS_MODELS") else DEFAULT_FILE


def load_config(path: Path | None = None) -> ModelConfig:
    path = path or config_path()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from None
    mode = data.get("mode", "hybrid")
    if mode not in MODES:
        raise ConfigError(f"mode must be one of {', '.join(MODES)}, not {mode!r}")
    providers = {
        name: ProviderSpec(
            name=name,
            kind=spec["kind"],
            base_url=spec["base_url"],
            key_env=spec.get("key_env"),
            free_suffix=spec.get("free_suffix"),
            options=dict(spec.get("options", {})),
        )
        for name, spec in data.get("providers", {}).items()
    }
    for spec in providers.values():
        if spec.kind not in ("openai", "ollama"):
            raise ConfigError(f"provider {spec.name}: unknown kind {spec.kind!r}")
    models = {}
    for name, spec in data.get("models", {}).items():
        if spec.get("provider") not in providers:
            raise ConfigError(f"model {name}: unknown provider {spec.get('provider')!r}")
        models[name] = ModelSpec(
            name=name,
            provider=spec["provider"],
            model=spec.get("model"),
            model_env=spec.get("model_env"),
            strict_schema=bool(spec.get("strict_schema", False)),
            context_tokens=int(spec.get("context_tokens", 8192)),
            paid=bool(spec.get("paid", True)),
            limits=Limits(**spec.get("limits", {})),
            options=dict(spec.get("options", {})),
        )
    chains = {job: list(names) for job, names in data.get("chains", {}).items()}
    for job, names in chains.items():
        unknown = [n for n in names if n not in models]
        if unknown:
            raise ConfigError(f"chain {job}: unknown models {', '.join(unknown)}")
    return ModelConfig(
        mode=mode,
        allow_paid=bool(data.get("allow_paid", False)),
        max_wait=float(data.get("max_wait_seconds", 60)),
        max_retries=int(data.get("max_retries", 3)),
        providers=providers,
        models=models,
        chains=chains,
    )


def build_chain(
    config: ModelConfig,
    job: str,
    env: Mapping[str, str] = os.environ,
    mode: Mode | None = None,
) -> tuple[list[ChatModel], list[str]]:
    """The usable models for a job, in order, and a note for each one left out."""
    if job not in config.chains:
        raise ConfigError(f"no chain for job {job!r} in the models config")
    mode = mode or config.mode
    chain: list[ChatModel] = []
    notes: list[str] = []
    for name in config.chains[job]:
        spec = config.models[name]
        provider = config.providers[spec.provider]
        if mode == "cloud" and provider.local:
            notes.append(f"{name}: local model, mode is cloud")
            continue
        if mode == "local" and not provider.local:
            notes.append(f"{name}: cloud model, mode is local")
            continue
        model_id = (env.get(spec.model_env) if spec.model_env else None) or spec.model
        if not model_id:
            notes.append(f"{name}: {spec.model_env} is not set")
            continue
        paid = spec.paid or bool(
            provider.free_suffix and not model_id.endswith(provider.free_suffix)
        )
        if paid and not config.allow_paid:
            notes.append(f"{name}: {model_id} can cost money and allow_paid is off")
            continue
        if provider.kind == "ollama":
            chain.append(
                OllamaChat(
                    name,
                    model=model_id,
                    base_url=provider.base_url,
                    context_tokens=spec.context_tokens,
                )
            )
            continue
        key = env.get(provider.key_env or "")
        if not key:
            notes.append(f"{name}: {provider.key_env} is not set")
            continue
        chain.append(
            OpenAICompatChat(
                name,
                base_url=provider.base_url,
                model=model_id,
                api_key=key,
                key_env=provider.key_env or "",
                capabilities=Capabilities(
                    strict_schema=spec.strict_schema,
                    context_tokens=spec.context_tokens,
                    paid=paid,
                    local=False,
                ),
                options={**provider.options, **spec.options},
            )
        )
    return chain, notes


def build_router(
    config: ModelConfig,
    job: str,
    ledger: UsageLedger,
    env: Mapping[str, str] = os.environ,
    mode: Mode | None = None,
    only: str | None = None,
    max_wait: float | None = None,
) -> tuple[Router, list[str]]:
    """`only` names the one model to use, with no fallback; `max_wait` overrides the config."""
    chain, notes = build_chain(config, job, env, mode)
    if only is not None:
        names = [m.name for m in chain]
        chain = [m for m in chain if m.name == only]
        if not chain:
            raise ConfigError(f"model {only!r} is not usable here; usable: {', '.join(names)}")
    if not chain:
        raise ConfigError(
            f"no usable model for {job!r}: " + ("; ".join(notes) or "the chain is empty")
        )
    limits = {m.name: config.models[m.name].limits for m in chain}
    router = Router(
        chain,
        limits,
        ledger,
        allow_paid=config.allow_paid,
        max_wait=config.max_wait if max_wait is None else max_wait,
        max_retries=config.max_retries,
    )
    return router, notes
