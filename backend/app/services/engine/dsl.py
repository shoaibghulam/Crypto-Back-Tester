"""Strategy JSON DSL: validation + condition-tree evaluation.

Implements the declarative condition tree from doc section 4. No ``eval`` and
no arbitrary code execution: a strategy is a nested dict of logical nodes
(``and``/``or``) and comparison nodes over three operand kinds (indicator
output, OHLCV price field, constant value). The engine walks the tree to
produce boolean masks over the candle series.

``validate_strategy`` fails fast at the API boundary, raising
:class:`StrategyValidationError` with a clear message.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from .indicators import OHLCV_FIELDS, REGISTRY
from .types import StrategyValidationError

# Allowed operators
LOGICAL_OPS: frozenset[str] = frozenset({"and", "or"})
COMPARISON_OPS: frozenset[str] = frozenset(
    {"<", ">", "<=", ">=", "crosses_above", "crosses_below"}
)
OPERAND_TYPES: frozenset[str] = frozenset({"indicator", "price", "value"})
DIRECTIONS: frozenset[str] = frozenset({"long_only", "short_only", "long_short"})


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def _valid_refs(strategy: dict[str, Any]) -> set[str]:
    """Build the set of legal ``instance.output`` refs from declared indicators.

    Raises on unknown indicator id or malformed indicator instance entries.
    """
    refs: set[str] = set()
    indicators = strategy.get("indicators", [])
    if not isinstance(indicators, list):
        raise StrategyValidationError("'indicators' must be a list.")
    for i, inst in enumerate(indicators):
        if not isinstance(inst, dict):
            raise StrategyValidationError(f"indicators[{i}] must be an object.")
        slug = inst.get("id")
        if slug not in REGISTRY:
            raise StrategyValidationError(
                f"Unknown indicator id {slug!r} at indicators[{i}]. "
                f"Known ids: {sorted(REGISTRY)}."
            )
        instance = inst.get("instance")
        if not isinstance(instance, str) or not instance:
            raise StrategyValidationError(
                f"indicators[{i}] is missing a non-empty 'instance' name."
            )
        params = inst.get("params", {})
        if params is not None and not isinstance(params, dict):
            raise StrategyValidationError(
                f"indicators[{i}].params must be an object or omitted."
            )
        for output in REGISTRY[slug].outputs:
            refs.add(f"{instance}.{output}")
    return refs


def _validate_operand(operand: Any, refs: set[str], path: str) -> None:
    if not isinstance(operand, dict):
        raise StrategyValidationError(f"{path}: operand must be an object.")
    otype = operand.get("type")
    if otype not in OPERAND_TYPES:
        raise StrategyValidationError(
            f"{path}: unknown operand type {otype!r}. "
            f"Expected one of {sorted(OPERAND_TYPES)}."
        )
    if otype == "indicator":
        ref = operand.get("ref")
        if ref not in refs:
            raise StrategyValidationError(
                f"{path}: indicator ref {ref!r} does not match any declared "
                f"indicator instance output. Valid refs: {sorted(refs)}."
            )
    elif otype == "price":
        field = operand.get("field")
        if field not in OHLCV_FIELDS:
            raise StrategyValidationError(
                f"{path}: price field {field!r} is not an OHLCV field "
                f"{list(OHLCV_FIELDS)}."
            )
    else:  # value
        val = operand.get("value")
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            raise StrategyValidationError(
                f"{path}: constant value must be a number, got {val!r}."
            )


def _validate_node(node: Any, refs: set[str], path: str) -> None:
    if not isinstance(node, dict):
        raise StrategyValidationError(f"{path}: condition node must be an object.")

    op = node.get("op")
    # Logical node
    if op in LOGICAL_OPS:
        conditions = node.get("conditions")
        if not isinstance(conditions, list) or not conditions:
            raise StrategyValidationError(
                f"{path}: '{op}' node requires a non-empty 'conditions' list."
            )
        for i, child in enumerate(conditions):
            _validate_node(child, refs, f"{path}.conditions[{i}]")
        return

    # Comparison node
    if "left" not in node or "right" not in node:
        raise StrategyValidationError(
            f"{path}: malformed node. Expected a logical node "
            f"({sorted(LOGICAL_OPS)}) or a comparison node with 'left', 'op', "
            f"'right'. Got keys {sorted(node)}."
        )
    if op not in COMPARISON_OPS:
        raise StrategyValidationError(
            f"{path}: unknown operator {op!r}. "
            f"Expected one of {sorted(COMPARISON_OPS)}."
        )
    _validate_operand(node["left"], refs, f"{path}.left")
    _validate_operand(node["right"], refs, f"{path}.right")


def validate_strategy(strategy: dict[str, Any]) -> None:
    """Validate a strategy DSL document, raising on any structural error.

    Checks: top-level shape, known direction, known indicator ids, well-formed
    entry/exit trees, known operand types and operators, and refs that resolve
    to a declared indicator instance output or an OHLCV field.
    """
    if not isinstance(strategy, dict):
        raise StrategyValidationError("strategy must be an object (dict).")

    direction = strategy.get("direction", "long_only")
    if direction not in DIRECTIONS:
        raise StrategyValidationError(
            f"Unknown direction {direction!r}. Expected one of {sorted(DIRECTIONS)}."
        )

    refs = _valid_refs(strategy)

    for key in ("entry", "exit"):
        tree = strategy.get(key)
        if tree is None:
            if key == "entry":
                raise StrategyValidationError("Strategy must define an 'entry' tree.")
            continue  # exit is optional (SL/TP-only exits are allowed)
        _validate_node(tree, refs, key)

    risk = strategy.get("risk", {})
    if risk is not None and not isinstance(risk, dict):
        raise StrategyValidationError("'risk' must be an object or omitted.")


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def eval_operand(operand: dict[str, Any], df: pd.DataFrame) -> Any:
    """Resolve an operand to a pandas Series (indicator/price) or scalar (value)."""
    otype = operand["type"]
    if otype == "indicator":
        return df[operand["ref"]]
    if otype == "price":
        return df[operand["field"]]
    return operand["value"]  # scalar, broadcast by pandas


def eval_node(node: dict[str, Any], df: pd.DataFrame) -> pd.Series:
    """Evaluate a condition tree to a boolean Series aligned to ``df.index``.

    NaN comparisons (warm-up bars) yield ``False`` so no trade fires on a
    warm-up bar. Crossover operators compare against the previous bar only,
    keeping the detection lookahead-safe.
    """
    op = node.get("op")
    if op in LOGICAL_OPS:
        subs = [eval_node(child, df) for child in node["conditions"]]
        combined = subs[0]
        for s in subs[1:]:
            combined = (combined & s) if op == "and" else (combined | s)
        return combined.fillna(False).astype(bool)

    left = eval_operand(node["left"], df)
    right = eval_operand(node["right"], df)

    if op == "<":
        result = left < right
    elif op == ">":
        result = left > right
    elif op == "<=":
        result = left <= right
    elif op == ">=":
        result = left >= right
    elif op == "crosses_above":
        prev_left = _shift(left)
        prev_right = _shift(right)
        result = (left > right) & (prev_left <= prev_right)
    elif op == "crosses_below":
        prev_left = _shift(left)
        prev_right = _shift(right)
        result = (left < right) & (prev_left >= prev_right)
    else:  # pragma: no cover - guarded by validation
        raise StrategyValidationError(f"Unknown operator {op!r}.")

    if isinstance(result, pd.Series):
        return result.fillna(False).astype(bool)
    # Scalar-vs-scalar comparison broadcast to full index.
    return pd.Series(bool(result), index=df.index, dtype=bool)


def _shift(operand: Any) -> Any:
    """Shift a Series by one bar; pass scalars through unchanged."""
    if isinstance(operand, pd.Series):
        return operand.shift(1)
    return operand
