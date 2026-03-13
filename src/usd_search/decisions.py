"""VariantSet decision manager — enumerate, select, and iterate over variant choices."""
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator

    from pxr import Usd


class VariantSetEnumerator:
    """Provides helpers for working with USD VariantSets on a prim.

    All operations use the native ``Usd.VariantSets`` API so that selection
    changes take effect immediately on the composed stage (O(1) reselection).
    """

    # ------------------------------------------------------------------
    # Enumeration
    # ------------------------------------------------------------------

    @staticmethod
    def enumerate_decisions(prim: Usd.Prim) -> list[tuple[str, list[str]]]:
        """Return a list of ``(vset_name, [variant_name, ...])`` for every
        VariantSet defined on *prim*.

        The variant names within each set are returned in their authored order.
        """
        result: list[tuple[str, list[str]]] = []
        vsets = prim.GetVariantSets()
        for name in vsets.GetNames():
            vset = vsets.GetVariantSet(name)
            variants = vset.GetVariantNames()
            result.append((name, list(variants)))
        return result

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    @staticmethod
    def select(prim: Usd.Prim, vset_name: str, variant_name: str) -> None:
        """Set the variant selection for *vset_name* on *prim*.

        This is an O(1) operation — USD merely updates the selection opinion
        and recomposes; it does not copy or duplicate any data.
        """
        vsets = prim.GetVariantSets()
        vset = vsets.GetVariantSet(vset_name)
        if variant_name not in vset.GetVariantNames():
            raise ValueError(
                f"Variant '{variant_name}' not found in VariantSet '{vset_name}' "
                f"on prim {prim.GetPath()}.  Available: {vset.GetVariantNames()}"
            )
        vset.SetVariantSelection(variant_name)

    # ------------------------------------------------------------------
    # Current state
    # ------------------------------------------------------------------

    @staticmethod
    def get_current_selections(prim: Usd.Prim) -> dict[str, str]:
        """Return a mapping of ``{vset_name: selected_variant}`` for all
        VariantSets on *prim* that currently have a selection.
        """
        selections: dict[str, str] = {}
        vsets = prim.GetVariantSets()
        for name in vsets.GetNames():
            sel = vsets.GetVariantSelection(name)
            if sel:
                selections[name] = sel
        return selections

    # ------------------------------------------------------------------
    # Iteration (context manager)
    # ------------------------------------------------------------------

    @staticmethod
    @contextmanager
    def iterate_variants(
        prim: Usd.Prim, vset_name: str
    ) -> Generator[Generator[str, None, None], None, None]:
        """Context manager that yields a generator of variant names.

        On entry the current selection is saved.  The inner generator yields
        each variant name *after* selecting it, so the caller can evaluate the
        stage in that state.  On exit the original selection is restored.

        Usage::

            with VariantSetEnumerator.iterate_variants(prim, "color") as variants:
                for name in variants:
                    score = objective(stage, prim)
        """
        vsets = prim.GetVariantSets()
        vset = vsets.GetVariantSet(vset_name)
        original = vsets.GetVariantSelection(vset_name)

        def _inner() -> Generator[str, None, None]:
            for variant_name in vset.GetVariantNames():
                vset.SetVariantSelection(variant_name)
                yield variant_name

        try:
            yield _inner()
        finally:
            # Restore original selection (O(1) reselection).
            if original:
                vset.SetVariantSelection(original)
            else:
                vset.ClearVariantSelection()
