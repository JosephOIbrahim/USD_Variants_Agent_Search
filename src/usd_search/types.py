"""Shared types for the USD composition search system."""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from pxr import Usd


class NodeType(enum.Enum):
    """Classification of composition nodes in the AND/OR tree."""

    AND = "and"
    OR = "or"


@dataclass(frozen=True)
class SearchResult:
    """Immutable result from a composition search.

    Attributes:
        score: The objective function value for this result.
        path: Ordered list of (variant_set_name, variant_name) selections.
        resolved_layer: Identifier of the resolved layer, if published.
        depth: Depth in the search tree where this result was found.
        nodes_evaluated: Total number of nodes evaluated during search.
    """

    score: float
    path: tuple[tuple[str, str], ...]
    resolved_layer: str | None = None
    depth: int = 0
    nodes_evaluated: int = 0


@dataclass
class SearchConfig:
    """Configuration for the composition search engine.

    Attributes:
        max_depth: Maximum search depth in the variant tree.
        max_branches: Maximum number of branches to explore at each level.
        timeout_seconds: Wall-clock timeout for the search.
        enable_pruning: Whether to prune unpromising branches.
        enable_transposition: Whether to use transposition cache.
        enable_safety: Whether to enforce safety constraints.
        payload_budget_mb: Memory budget for payload loading in MB.

    Note:
        The search strategy is passed directly to the engine constructor
        (like ``safety_validator``), not stored in this config.  See
        :class:`SearchStrategy` and ``CompositionSearchEngine.__init__``.
    """

    max_depth: int = 5
    max_branches: int = 50
    timeout_seconds: float = 30.0
    enable_pruning: bool = True
    enable_transposition: bool = True
    enable_safety: bool = True
    payload_budget_mb: float = 512.0


@runtime_checkable
class ObjectiveFunction(Protocol):
    """Protocol for objective functions that score a prim configuration."""

    def __call__(self, stage: Usd.Stage, prim: Usd.Prim) -> float: ...


@runtime_checkable
class SafetyValidator(Protocol):
    """Protocol for safety validators that enforce constraints."""

    def validate(self, stage: Usd.Stage, prim: Usd.Prim) -> bool: ...

    def get_violations(self, stage: Usd.Stage, prim: Usd.Prim) -> list[str]: ...


@runtime_checkable
class SearchStrategy(Protocol):
    """Protocol for search strategies that select the next branch to explore."""

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]: ...


@dataclass
class AgentConfig:
    """Configuration for a search agent in multi-agent coordination.

    Attributes:
        agent_id: Unique identifier for this agent.
        partition_strategy: Name of the partition strategy to use.
        shared_stage_path: File path to the shared coordination stage.
    """

    agent_id: str = "agent_0"
    partition_strategy: str = "round_robin"
    shared_stage_path: str = ""
