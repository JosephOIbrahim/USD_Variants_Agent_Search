"""AND/OR decomposition of USD composition arcs."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from usd_search.types import NodeType

if TYPE_CHECKING:
    from pxr import Usd


class ANDORDecomposer:
    """Classifies USD composition structure into AND/OR decision nodes.

    - **AND nodes** (References, Inherits, Specializes): all children must be
      satisfied; the aggregate value is the *minimum* of child values.
    - **OR nodes** (VariantSets): exactly one child is chosen; the aggregate
      value is the *maximum* of child values.
    """

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    @staticmethod
    def classify(prim: "Usd.Prim") -> NodeType:
        """Return :attr:`NodeType.OR` if *prim* has any VariantSets,
        otherwise :attr:`NodeType.AND`.

        The rationale: VariantSets represent a *choice* (OR), while
        References and other composition arcs represent *all-of*
        constraints (AND).
        """
        vsets = prim.GetVariantSets()
        if vsets.GetNames():
            return NodeType.OR
        return NodeType.AND

    # ------------------------------------------------------------------
    # Value propagation
    # ------------------------------------------------------------------

    @staticmethod
    def propagate_value(node_type: NodeType, child_values: list[float]) -> float:
        """Combine *child_values* according to the semantics of *node_type*.

        - ``AND`` -> ``min(child_values)``  (all must be satisfied)
        - ``OR``  -> ``max(child_values)``  (best choice wins)

        Returns ``0.0`` when *child_values* is empty.
        """
        if not child_values:
            return 0.0
        if node_type is NodeType.AND:
            return min(child_values)
        return max(child_values)

    # ------------------------------------------------------------------
    # Tree construction
    # ------------------------------------------------------------------

    def build_tree(self, stage: "Usd.Stage", root_path: str) -> dict[str, Any]:
        """Recursively build an AND/OR tree rooted at *root_path*.

        Each node is a dict::

            {
                "path": "/Root/Child",
                "type": NodeType.AND | NodeType.OR,
                "variant_sets": {"color": ["red", "green", "blue"]},
                "children": [<child nodes>],
            }

        ``variant_sets`` is populated only for OR nodes.  ``children`` are
        the direct USD children of the prim.
        """
        from pxr import Sdf  # noqa: F811 — runtime import

        prim = stage.GetPrimAtPath(Sdf.Path(root_path))
        if not prim or not prim.IsValid():
            return {"path": root_path, "type": NodeType.AND, "variant_sets": {}, "children": []}

        node_type = self.classify(prim)

        variant_sets: dict[str, list[str]] = {}
        if node_type is NodeType.OR:
            vsets = prim.GetVariantSets()
            for name in vsets.GetNames():
                vset = vsets.GetVariantSet(name)
                variant_sets[name] = list(vset.GetVariantNames())

        children: list[dict[str, Any]] = []
        for child in prim.GetChildren():
            children.append(self.build_tree(stage, str(child.GetPath())))

        return {
            "path": root_path,
            "type": node_type,
            "variant_sets": variant_sets,
            "children": children,
        }
