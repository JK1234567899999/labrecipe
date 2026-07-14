"""Public package interface for LabRecipe."""

from .analyses.models import AnalysisResult, AnalysisRunResult, AnalysisTable, MetricRecord
from .api import (
    InspectionResult,
    analyze_source,
    inspect_source,
    load_recipe,
    plan_recipe,
    transform_source,
    validate_recipe,
)
from .diagnostics import Diagnostic, DiagnosticSeverity, promote_warnings, render_diagnostics
from .errors import (
    DataValidationError,
    LabRecipeError,
    RecipeSyntaxError,
    RecipeValidationError,
    SerializationError,
    SourceFormatError,
    SourceNotFoundError,
    TransformError,
    UnknownOperationError,
)
from .hashing import canonical_json, hash_bytes, hash_canonical_json, hash_file
from .plan import ExecutionPlan, PlannedOperation
from .provenance import (
    ArtifactRecord,
    ArtifactSpec,
    EnvironmentFacts,
    Manifest,
    ManifestIdentity,
    RunResult,
    StageReference,
    StepProvenance,
    build_manifest,
    validate_manifest,
)
from .recipe import (
    Recipe,
    RecipeDocument,
    load_recipe_bytes,
    recipe_json_schema,
)
from .registry import (
    OperationCategory,
    OperationRegistry,
    RegistryEntry,
    default_registry,
)
from .science import ScientificRunResult
from .transforms.models import (
    FrameSnapshot,
    MethodEvidence,
    PointMask,
    StageStore,
    TransformRecord,
    TransformRunResult,
)
from .visualization.models import (
    FigureRunResult,
    FigureSpec,
    PlotDataReference,
    PlotEvidence,
    RenderedAsset,
    RenderedFigure,
)

__all__ = [
    "AnalysisResult",
    "AnalysisRunResult",
    "AnalysisTable",
    "ArtifactRecord",
    "ArtifactSpec",
    "DataValidationError",
    "Diagnostic",
    "DiagnosticSeverity",
    "EnvironmentFacts",
    "ExecutionPlan",
    "FigureRunResult",
    "FigureSpec",
    "FrameSnapshot",
    "InspectionResult",
    "LabRecipeError",
    "Manifest",
    "ManifestIdentity",
    "MethodEvidence",
    "MetricRecord",
    "OperationCategory",
    "OperationRegistry",
    "PlannedOperation",
    "PlotDataReference",
    "PlotEvidence",
    "PointMask",
    "Recipe",
    "RecipeDocument",
    "RecipeSyntaxError",
    "RecipeValidationError",
    "RegistryEntry",
    "RenderedAsset",
    "RenderedFigure",
    "RunResult",
    "ScientificRunResult",
    "SerializationError",
    "SourceFormatError",
    "SourceNotFoundError",
    "StageReference",
    "StageStore",
    "StepProvenance",
    "TransformError",
    "TransformRecord",
    "TransformRunResult",
    "UnknownOperationError",
    "analyze_source",
    "build_manifest",
    "canonical_json",
    "default_registry",
    "hash_bytes",
    "hash_canonical_json",
    "hash_file",
    "inspect_source",
    "load_recipe",
    "load_recipe_bytes",
    "plan_recipe",
    "promote_warnings",
    "recipe_json_schema",
    "render_diagnostics",
    "transform_source",
    "validate_manifest",
    "validate_recipe",
]

__version__ = "0.1.0"
