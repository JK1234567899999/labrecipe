"""Domain-separated operation-scoped NumPy randomness."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import RecipeValidationError
from .hashing import canonical_json

RNG_DOMAIN = "labrecipe.operation-seed.v1"


@dataclass(frozen=True, slots=True)
class OperationRngRecord:
    domain: str
    derivation: str
    bit_generator: str
    run_seed: int
    kind: str
    operation_id: str
    derived_entropy_hex: str
    algorithm: str
    provider: str
    provider_version: str
    resample_count: int | None
    batch_count: int | None

    def as_record(self) -> dict[str, str | int | None]:
        return {
            "domain": self.domain,
            "derivation": self.derivation,
            "bit_generator": self.bit_generator,
            "run_seed": self.run_seed,
            "kind": self.kind,
            "operation_id": self.operation_id,
            "derived_entropy_hex": self.derived_entropy_hex,
            "algorithm": self.algorithm,
            "provider": self.provider,
            "provider_version": self.provider_version,
            "resample_count": self.resample_count,
            "batch_count": self.batch_count,
        }


def _invalid(code: str, message: str, location: str, hint: str) -> RecipeValidationError:
    return RecipeValidationError(
        diagnostics=[
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage="plan",
                message=message,
                location=location,
                count=1,
                details={},
                hint=hint,
            )
        ]
    )


def derive_operation_rng(
    run_seed: int | None,
    kind: str,
    operation_id: str,
    *,
    algorithm: str = "numpy.Generator",
    provider: str = "numpy",
    provider_version: str = np.__version__,
    resample_count: int | None = None,
    batch_count: int | None = None,
    stochastic: bool = False,
) -> tuple[np.random.Generator, OperationRngRecord]:
    """Create one deterministic PCG64 stream without touching global NumPy state."""

    if run_seed is None:
        raise _invalid(
            "RNG_SEED_REQUIRED",
            "A stochastic operation requires recipe.random_seed.",
            "random_seed",
            "Set one non-negative integer run seed.",
        )
    if isinstance(run_seed, bool) or not isinstance(run_seed, int) or run_seed < 0:
        raise _invalid(
            "RNG_SEED_INVALID",
            "Operation run seed must be a non-negative integer.",
            "random_seed",
            "Set one non-negative integer run seed.",
        )
    if not kind or not operation_id:
        raise _invalid(
            "RNG_OPERATION_ID_INVALID",
            "RNG kind and stable operation ID must be nonempty.",
            "operation",
            "Declare one stable recipe operation ID and category.",
        )
    if stochastic and (
        not algorithm
        or not provider
        or resample_count is None
        or batch_count is None
        or resample_count < 0
        or batch_count < 1
    ):
        raise _invalid(
            "RNG_FACTS_REQUIRED",
            (
                "A declared stochastic operation requires algorithm, provider, "
                "resample, and batch facts."
            ),
            f"{kind}.{operation_id}",
            "Declare non-negative resample_count and positive batch_count before execution.",
        )

    payload = {
        "domain": RNG_DOMAIN,
        "run_seed": run_seed,
        "kind": kind,
        "operation_id": operation_id,
    }
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).digest()
    entropy = int.from_bytes(digest, byteorder="big", signed=False)
    generator = np.random.Generator(np.random.PCG64(entropy))
    record = OperationRngRecord(
        domain=RNG_DOMAIN,
        derivation="sha256(canonical-json)->unsigned-big-endian-entropy",
        bit_generator="PCG64",
        run_seed=run_seed,
        kind=kind,
        operation_id=operation_id,
        derived_entropy_hex=digest.hex(),
        algorithm=algorithm,
        provider=provider,
        provider_version=provider_version,
        resample_count=resample_count,
        batch_count=batch_count,
    )
    return generator, record
