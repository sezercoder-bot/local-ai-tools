"""Declarative multi-step Tool Pipeline / DAG runner with variable interpolation, conditions, and traces."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import operator
from pathlib import Path
import re
from time import perf_counter
from typing import Any

from core.registry import ToolRegistry

STEP_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
DIRECT_STEP_REF_RE = re.compile(r"\bsteps\.([A-Za-z_][A-Za-z0-9_-]*)\b")
PATH_TOKEN_RE = re.compile(r"(?:\.(?P<dotkey>[^.\[\]]+))|(?:\[(?P<idx>\d+)\])|(?P<firstkey>[^.\[\]]+)")
MAX_PIPELINE_STEPS = 100

_COMPARE_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


class PipelineError(Exception):
    """Base error for pipeline validation or execution."""


class PipelineValidationError(PipelineError):
    """Raised when a pipeline JSON spec fails schema, reference, or DAG cycle validation."""

    def __init__(self, message: str, *, errors: list[str] | None = None, cycle: list[str] | None = None):
        super().__init__(message)
        self.message = message
        self.errors = errors or [message]
        self.cycle = cycle

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": False,
            "valid": False,
            "error": self.message,
            "errors": self.errors,
        }
        if self.cycle:
            payload["cycle"] = self.cycle
        return payload


class PipelineInterpolationError(PipelineError):
    """Raised when a {{steps.id.output...}} or {{vars.key}} expression cannot be resolved."""


class PipelineConditionError(PipelineError):
    """Raised when a step's 'when' condition is malformed or cannot be evaluated."""


@dataclass(frozen=True)
class PipelineStep:
    id: str
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    when: str | bool | None = None
    continue_on_error: bool = False
    description: str = ""


@dataclass(frozen=True)
class ValidatedPipeline:
    name: str
    description: str
    vars: dict[str, Any]
    continue_on_error: bool
    steps: dict[str, PipelineStep]
    execution_order: list[str]
    dependencies: dict[str, list[str]]
    step_levels: dict[str, int]
    levels: list[list[str]]


def _extract_placeholders(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        for match in PLACEHOLDER_RE.finditer(value):
            found.append(match.group(1).strip())
    elif isinstance(value, dict):
        for v in value.values():
            found.extend(_extract_placeholders(v))
    elif isinstance(value, list):
        for item in value:
            found.extend(_extract_placeholders(item))
    return found


def _parse_path_segments(expr: str) -> list[str | int]:
    """Parse dot/index expressions such as 'steps.s1.output.items[0].name'."""

    expr = expr.strip()
    if not expr:
        raise PipelineInterpolationError("Empty interpolation expression.")
    segments: list[str | int] = []
    pos = 0
    length = len(expr)
    while pos < length:
        match = PATH_TOKEN_RE.match(expr, pos)
        if match is None:
            raise PipelineInterpolationError(f"Invalid path syntax near position {pos}: {expr!r}")
        if match.group("firstkey") is not None and pos > 0:
            raise PipelineInterpolationError(f"Invalid path syntax near position {pos}: {expr!r}")
        pos = match.end()
        if match.group("idx") is not None:
            segments.append(int(match.group("idx")))
        else:
            key = match.group("dotkey") if match.group("dotkey") is not None else match.group("firstkey")
            assert key is not None
            if key.startswith("__"):
                raise PipelineInterpolationError(f"Disallowed attribute segment: {key!r}")
            segments.append(key)
    return segments


def _extract_step_dependency(expr: str) -> tuple[str | None, str | None]:
    """Validate a placeholder path and return (referenced_step_id, error_message)."""

    try:
        segments = _parse_path_segments(expr)
    except PipelineInterpolationError as err:
        return None, str(err)

    if not segments:
        return None, f"Empty reference: {expr!r}"
    root_ns = segments[0]
    if root_ns == "steps":
        if len(segments) < 2 or not isinstance(segments[1], str):
            return None, f"Step reference must specify a step id (e.g. steps.<id>.output): {expr!r}"
        return segments[1], None
    if root_ns == "vars":
        if len(segments) < 2 or not isinstance(segments[1], str):
            return None, f"Variable reference must specify a key (e.g. vars.<key>): {expr!r}"
        return None, None
    return None, f"Unsupported reference namespace '{root_ns}' in {expr!r} (expected 'steps' or 'vars')."


def _find_cycle(nodes: list[str], deps: dict[str, list[str]]) -> list[str]:
    """Return one deterministic cycle path [a, b, ..., a] in the dependency graph."""

    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for dep in deps.get(node, []):
            dep_state = state.get(dep, 0)
            if dep_state == 1:
                idx = stack.index(dep)
                return [*stack[idx:], dep]
            if dep_state == 0:
                found = dfs(dep)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for n in nodes:
        if state.get(n, 0) == 0:
            found = dfs(n)
            if found:
                return found
    return []


def _validate_when_syntax(when_expr: str) -> None:
    """Syntax-check a 'when' expression without evaluating runtime values."""

    stripped = when_expr.strip()
    if not stripped:
        return
    rewritten = PLACEHOLDER_RE.sub(lambda _m: "__placeholder__", stripped)
    try:
        tree = ast.parse(rewritten, mode="eval")
    except SyntaxError as error:
        raise PipelineConditionError(f"Invalid 'when' expression syntax: {error.msg}") from error
    _validate_condition_ast(tree.body)


def _validate_condition_ast(node: ast.AST) -> None:
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (str, int, float, bool, type(None))):
            raise PipelineConditionError(f"Unsupported constant type in 'when': {type(node.value).__name__}")
        return
    if isinstance(node, ast.Name):
        return
    if isinstance(node, ast.Attribute):
        if node.attr.startswith("_"):
            raise PipelineConditionError(f"Disallowed private attribute in 'when': {node.attr}")
        _validate_condition_ast(node.value)
        return
    if isinstance(node, ast.Subscript):
        _validate_condition_ast(node.value)
        _validate_condition_ast(node.slice)
        return
    if isinstance(node, (ast.List, ast.Tuple)):
        for elt in node.elts:
            _validate_condition_ast(elt)
        return
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        for val in node.values:
            _validate_condition_ast(val)
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.UAdd, ast.USub)):
        _validate_condition_ast(node.operand)
        return
    if isinstance(node, ast.Compare):
        _validate_condition_ast(node.left)
        for op, comparator in zip(node.ops, node.comparators):
            if type(op) not in _COMPARE_OPS:
                raise PipelineConditionError(f"Unsupported comparison operator in 'when': {type(op).__name__}")
            _validate_condition_ast(comparator)
        return
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "len" and not node.keywords and len(node.args) == 1:
            _validate_condition_ast(node.args[0])
            return
        raise PipelineConditionError("Only len(...) function calls are permitted in 'when' expressions.")
    raise PipelineConditionError(f"Unsupported expression construct in 'when': {type(node).__name__}")


def validate_pipeline(
    spec: dict[str, Any],
    registry: ToolRegistry | None = None,
) -> ValidatedPipeline:
    """Validate pipeline schema, tool names, references, conditions, and DAG acyclicity."""

    if not isinstance(spec, dict):
        raise PipelineValidationError("Pipeline specification must be a JSON object.")

    errors: list[str] = []

    raw_name = spec.get("name", "unnamed-pipeline")
    if not isinstance(raw_name, str) or not raw_name.strip():
        errors.append("Pipeline 'name' must be a non-empty string.")
        name = "unnamed-pipeline"
    else:
        name = raw_name.strip()

    raw_desc = spec.get("description", "")
    if not isinstance(raw_desc, str):
        errors.append("Pipeline 'description' must be a string.")
        description = ""
    else:
        description = raw_desc

    raw_vars = spec.get("vars", {})
    if raw_vars is None:
        raw_vars = {}
    if not isinstance(raw_vars, dict):
        errors.append("Pipeline 'vars' must be a JSON object.")
        pipeline_vars: dict[str, Any] = {}
    else:
        pipeline_vars = dict(raw_vars)
        for k in pipeline_vars:
            if not isinstance(k, str) or not STEP_ID_RE.match(k):
                errors.append(f"Invalid variable name {k!r}: must match {STEP_ID_RE.pattern}.")

    raw_coe = spec.get("continue_on_error", False)
    if not isinstance(raw_coe, bool):
        errors.append("Pipeline 'continue_on_error' must be a boolean.")
        pipeline_coe = False
    else:
        pipeline_coe = raw_coe

    raw_steps = spec.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        errors.append("Pipeline 'steps' must be a non-empty list of step objects.")
        raise PipelineValidationError("; ".join(errors), errors=errors)
    if len(raw_steps) > MAX_PIPELINE_STEPS:
        errors.append(f"Pipeline exceeds maximum allowed step count ({MAX_PIPELINE_STEPS}).")
        raise PipelineValidationError("; ".join(errors), errors=errors)

    steps_map: dict[str, PipelineStep] = {}
    step_order_index: dict[str, int] = {}

    for idx, raw_step in enumerate(raw_steps):
        if not isinstance(raw_step, dict):
            errors.append(f"Step at index {idx} must be a JSON object.")
            continue
        raw_id = raw_step.get("id")
        if not isinstance(raw_id, str) or not STEP_ID_RE.match(raw_id):
            errors.append(f"Step at index {idx} has invalid 'id': {raw_id!r} (must match {STEP_ID_RE.pattern}).")
            continue
        if raw_id in steps_map:
            errors.append(f"Duplicate step id: {raw_id!r}.")
            continue

        raw_tool = raw_step.get("tool")
        if not isinstance(raw_tool, str) or not raw_tool.strip():
            errors.append(f"Step '{raw_id}' must specify a non-empty string 'tool'.")
            tool_name = ""
        else:
            tool_name = raw_tool.strip()
            if registry is not None and not registry.has_tool(tool_name):
                errors.append(f"Step '{raw_id}' references unknown tool '{tool_name}'.")

        raw_args = raw_step.get("args", {})
        if raw_args is None:
            raw_args = {}
        if not isinstance(raw_args, dict):
            errors.append(f"Step '{raw_id}' field 'args' must be a JSON object.")
            step_args: dict[str, Any] = {}
        else:
            step_args = raw_args

        raw_deps = raw_step.get("depends_on", [])
        if raw_deps is None:
            raw_deps = []
        deps_list: list[str] = []
        if not isinstance(raw_deps, list) or any(not isinstance(d, str) or not d.strip() for d in raw_deps):
            errors.append(f"Step '{raw_id}' field 'depends_on' must be a list of non-empty step IDs.")
        else:
            deps_list = [d.strip() for d in raw_deps]

        raw_when = raw_step.get("when")
        if raw_when is not None and not isinstance(raw_when, (str, bool)):
            errors.append(f"Step '{raw_id}' field 'when' must be a string or boolean.")
            when_val: str | bool | None = None
        else:
            when_val = raw_when
            if isinstance(when_val, str):
                try:
                    _validate_when_syntax(when_val)
                except PipelineConditionError as err:
                    errors.append(f"Step '{raw_id}': {err}")

        raw_step_coe = raw_step.get("continue_on_error", False)
        if not isinstance(raw_step_coe, bool):
            errors.append(f"Step '{raw_id}' field 'continue_on_error' must be a boolean.")
            step_coe = False
        else:
            step_coe = raw_step_coe

        raw_step_desc = raw_step.get("description", "")
        if not isinstance(raw_step_desc, str):
            errors.append(f"Step '{raw_id}' field 'description' must be a string.")
            step_desc = ""
        else:
            step_desc = raw_step_desc

        steps_map[raw_id] = PipelineStep(
            id=raw_id,
            tool=tool_name,
            args=step_args,
            depends_on=tuple(deps_list),
            when=when_val,
            continue_on_error=step_coe,
            description=step_desc,
        )
        step_order_index[raw_id] = idx

    # Resolve explicit + implicit dependencies and validate step references
    effective_deps: dict[str, list[str]] = {}
    for sid, step in steps_map.items():
        dep_set: list[str] = []
        seen: set[str] = set()

        def _add_dep(dep_id: str, source: str) -> None:
            if dep_id == sid:
                errors.append(f"Step '{sid}' cannot depend on itself ({source}).")
                return
            if dep_id not in steps_map:
                errors.append(f"Step '{sid}' references unknown step '{dep_id}' ({source}).")
                return
            if dep_id not in seen:
                seen.add(dep_id)
                dep_set.append(dep_id)

        for dep_id in step.depends_on:
            _add_dep(dep_id, "depends_on")

        for expr in _extract_placeholders(step.args):
            ref_step, err_msg = _extract_step_dependency(expr)
            if err_msg:
                errors.append(f"Step '{sid}' args interpolation error: {err_msg}")
            elif ref_step is not None:
                _add_dep(ref_step, f"{{{{{expr}}}}}")

        if isinstance(step.when, str):
            for expr in _extract_placeholders(step.when):
                ref_step, err_msg = _extract_step_dependency(expr)
                if err_msg:
                    errors.append(f"Step '{sid}' when interpolation error: {err_msg}")
                elif ref_step is not None:
                    _add_dep(ref_step, f"when {{{{{expr}}}}}")
            # Also capture bare steps.<id> references in 'when'
            without_braces = PLACEHOLDER_RE.sub(" ", step.when)
            for match in DIRECT_STEP_REF_RE.finditer(without_braces):
                _add_dep(match.group(1), f"when steps.{match.group(1)}")

        effective_deps[sid] = dep_set

    if errors:
        raise PipelineValidationError(f"Pipeline validation failed ({len(errors)} error(s)): {errors[0]}", errors=errors)

    # Wave-ordered topological sort via Kahn's algorithm (deterministic tie-breaking by spec index)
    in_degree: dict[str, int] = {sid: len(effective_deps[sid]) for sid in steps_map}
    dependents: dict[str, list[str]] = {sid: [] for sid in steps_map}
    for sid, deps in effective_deps.items():
        for dep in deps:
            dependents[dep].append(sid)

    current_wave = sorted((sid for sid, deg in in_degree.items() if deg == 0), key=lambda s: step_order_index[s])
    execution_order: list[str] = []
    levels: list[list[str]] = []
    step_levels: dict[str, int] = {}

    while current_wave:
        level_idx = len(levels)
        levels.append(current_wave)
        next_wave: list[str] = []
        for current in current_wave:
            execution_order.append(current)
            step_levels[current] = level_idx
            for nxt in dependents[current]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    next_wave.append(nxt)
        current_wave = sorted(next_wave, key=lambda s: step_order_index[s])

    if len(execution_order) != len(steps_map):
        cycle = _find_cycle(list(steps_map.keys()), effective_deps)
        cycle_desc = " -> ".join(cycle) if cycle else "unknown cycle"
        raise PipelineValidationError(
            f"Cycle detected in pipeline DAG: {cycle_desc}",
            errors=[f"Cycle detected in pipeline DAG: {cycle_desc}"],
            cycle=cycle,
        )

    return ValidatedPipeline(
        name=name,
        description=description,
        vars=pipeline_vars,
        continue_on_error=pipeline_coe,
        steps=steps_map,
        execution_order=execution_order,
        dependencies=effective_deps,
        step_levels=step_levels,
        levels=levels,
    )


def _resolve_reference(expr: str, context: dict[str, Any]) -> Any:
    segments = _parse_path_segments(expr)
    current: Any = context
    traversed: list[str] = []
    for seg in segments:
        if isinstance(seg, int):
            if not isinstance(current, list) or seg < 0 or seg >= len(current):
                raise PipelineInterpolationError(
                    f"Index [{seg}] out of range while resolving '{expr}' at '{''.join(traversed)}'."
                )
            current = current[seg]
            traversed.append(f"[{seg}]")
        else:
            if not isinstance(current, dict) or seg not in current:
                available = ", ".join(sorted(map(str, current.keys()))[:12]) if isinstance(current, dict) else ""
                hint = f" Available keys: {available}." if available else ""
                raise PipelineInterpolationError(
                    f"Key '{seg}' not found while resolving '{expr}'.{hint}"
                )
            current = current[seg]
            traversed.append(f".{seg}" if traversed else seg)
    return current


def _stringify_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def interpolate_value(value: Any, context: dict[str, Any]) -> Any:
    """Recursively interpolate {{steps.id.output...}} and {{vars.key}} placeholders."""

    if isinstance(value, str):
        matches = list(PLACEHOLDER_RE.finditer(value))
        if not matches:
            return value
        # Preserve native JSON type when the entire string is a single placeholder.
        if len(matches) == 1 and matches[0].span() == (0, len(value)):
            return _resolve_reference(matches[0].group(1), context)

        parts: list[str] = []
        last = 0
        for match in matches:
            parts.append(value[last : match.start()])
            resolved = _resolve_reference(match.group(1), context)
            parts.append(_stringify_value(resolved))
            last = match.end()
        parts.append(value[last:])
        return "".join(parts)

    if isinstance(value, list):
        return [interpolate_value(item, context) for item in value]
    if isinstance(value, dict):
        return {k: interpolate_value(v, context) for k, v in value.items()}
    return value


def _eval_condition_node(node: ast.AST, env: dict[str, Any], context: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in {"true", "True"}:
            return True
        if node.id in {"false", "False"}:
            return False
        if node.id in {"null", "none", "None"}:
            return None
        if node.id in {"steps", "vars"}:
            return context[node.id]
        raise PipelineConditionError(f"Unknown identifier in 'when': {node.id!r}")
    if isinstance(node, ast.Attribute):
        if node.attr.startswith("_"):
            raise PipelineConditionError(f"Disallowed attribute in 'when': {node.attr!r}")
        base = _eval_condition_node(node.value, env, context)
        if isinstance(base, dict) and node.attr in base:
            return base[node.attr]
        raise PipelineConditionError(f"Key '{node.attr}' not found while evaluating 'when'.")
    if isinstance(node, ast.Subscript):
        base = _eval_condition_node(node.value, env, context)
        key = _eval_condition_node(node.slice, env, context)
        try:
            if isinstance(base, dict):
                return base[key]
            if isinstance(base, (list, tuple, str)) and isinstance(key, int) and not isinstance(key, bool):
                return base[key]
        except (KeyError, IndexError) as error:
            raise PipelineConditionError(f"Lookup failed for [{key!r}] in 'when'.") from error
        raise PipelineConditionError(f"Cannot index {type(base).__name__} with {type(key).__name__} in 'when'.")
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval_condition_node(elt, env, context) for elt in node.elts]
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            for value_node in node.values:
                if not bool(_eval_condition_node(value_node, env, context)):
                    return False
            return True
        if isinstance(node.op, ast.Or):
            for value_node in node.values:
                if bool(_eval_condition_node(value_node, env, context)):
                    return True
            return False
    if isinstance(node, ast.UnaryOp):
        operand = _eval_condition_node(node.operand, env, context)
        if isinstance(node.op, ast.Not):
            return not bool(operand)
        if isinstance(node.op, (ast.UAdd, ast.USub)):
            if isinstance(operand, bool) or not isinstance(operand, (int, float)):
                raise PipelineConditionError(
                    f"Unary numeric operator cannot be applied to {type(operand).__name__} in 'when'."
                )
            return +operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.Compare):
        left = _eval_condition_node(node.left, env, context)
        for op, comp_node in zip(node.ops, node.comparators):
            right = _eval_condition_node(comp_node, env, context)
            fn = _COMPARE_OPS.get(type(op))
            if fn is None:
                raise PipelineConditionError(f"Unsupported comparison operator: {type(op).__name__}")
            try:
                passed = bool(fn(left, right))
            except TypeError as error:
                raise PipelineConditionError(
                    f"Cannot compare {type(left).__name__} and {type(right).__name__} in 'when'."
                ) from error
            if not passed:
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "len" and not node.keywords and len(node.args) == 1:
            target = _eval_condition_node(node.args[0], env, context)
            try:
                return len(target)
            except TypeError as error:
                raise PipelineConditionError(f"len() unsupported on {type(target).__name__}") from error
    raise PipelineConditionError(f"Unsupported AST node in 'when': {type(node).__name__}")


def evaluate_when(when: str | bool | None, context: dict[str, Any]) -> bool:
    """Safely evaluate a step's 'when' condition without using eval()."""

    if when is None:
        return True
    if isinstance(when, bool):
        return when
    stripped = when.strip()
    if not stripped:
        return True

    env: dict[str, Any] = {}
    counter = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal counter
        ref_name = f"__ref_{counter}"
        counter += 1
        env[ref_name] = _resolve_reference(match.group(1), context)
        return ref_name

    rewritten = PLACEHOLDER_RE.sub(_replace, stripped)
    try:
        tree = ast.parse(rewritten, mode="eval")
    except SyntaxError as error:
        raise PipelineConditionError(f"Invalid 'when' syntax: {error.msg}") from error
    return bool(_eval_condition_node(tree.body, env, context))


def _when_inspects_step_status(when: str | bool | None, dep_id: str) -> bool:
    if not isinstance(when, str):
        return False
    return bool(re.search(rf"\bsteps\.{re.escape(dep_id)}\.(?:status|ok)\b", when))


def run_pipeline(
    spec: dict[str, Any],
    registry: ToolRegistry,
    *,
    dry_run: bool = False,
    vars_override: dict[str, Any] | None = None,
    continue_on_error: bool = False,
) -> dict[str, Any]:
    """Validate and execute (or dry-run) a declarative JSON tool pipeline."""

    plan = validate_pipeline(spec, registry=registry)
    merged_vars = {**plan.vars, **(vars_override or {})}
    effective_coe = plan.continue_on_error or continue_on_error

    if dry_run:
        planned_steps = []
        for sid in plan.execution_order:
            step = plan.steps[sid]
            planned_steps.append(
                {
                    "id": step.id,
                    "tool": step.tool,
                    "description": step.description,
                    "depends_on": list(plan.dependencies[sid]),
                    "level": plan.step_levels[sid],
                    "when": step.when,
                    "status": "planned",
                    "latency_ms": 0.0,
                    "args": step.args,
                }
            )
        return {
            "ok": True,
            "valid": True,
            "dry_run": True,
            "pipeline": plan.name,
            "description": plan.description,
            "vars": merged_vars,
            "execution_order": plan.execution_order,
            "levels": plan.levels,
            "total_latency_ms": 0.0,
            "summary": {
                "total": len(planned_steps),
                "planned": len(planned_steps),
                "succeeded": 0,
                "failed": 0,
                "skipped": 0,
            },
            "steps": planned_steps,
        }

    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pipeline_started = perf_counter()
    context: dict[str, Any] = {"vars": merged_vars, "steps": {}}
    trace_steps: list[dict[str, Any]] = []

    succeeded = 0
    failed = 0
    skipped = 0
    halted_by: str | None = None

    for sid in plan.execution_order:
        step = plan.steps[sid]
        deps = plan.dependencies[sid]
        level = plan.step_levels[sid]

        skip_reason: str | None = None
        if halted_by is not None:
            skip_reason = f"halted after failure in step '{halted_by}'"
        else:
            for dep in deps:
                dep_state = context["steps"].get(dep, {})
                dep_status = dep_state.get("status")
                if dep_status in {"error", "skipped"} and not _when_inspects_step_status(step.when, dep):
                    skip_reason = f"dependency '{dep}' {dep_status}"
                    break

        if skip_reason is not None:
            skipped += 1
            context["steps"][sid] = {"status": "skipped", "ok": False, "output": None, "latency_ms": 0.0}
            trace_steps.append(
                {
                    "id": step.id,
                    "tool": step.tool,
                    "description": step.description,
                    "depends_on": deps,
                    "level": level,
                    "when": step.when,
                    "condition_result": None,
                    "status": "skipped",
                    "skip_reason": skip_reason,
                    "latency_ms": 0.0,
                    "resolved_args": None,
                    "output": None,
                }
            )
            continue

        step_started = perf_counter()
        try:
            cond_ok = evaluate_when(step.when, context)
        except (PipelineConditionError, PipelineInterpolationError) as error:
            elapsed_ms = round((perf_counter() - step_started) * 1000.0, 3)
            failed += 1
            err_output = {"ok": False, "error": str(error)}
            context["steps"][sid] = {"status": "error", "ok": False, "output": err_output, "latency_ms": elapsed_ms}
            trace_steps.append(
                {
                    "id": step.id,
                    "tool": step.tool,
                    "description": step.description,
                    "depends_on": deps,
                    "level": level,
                    "when": step.when,
                    "condition_result": None,
                    "status": "error",
                    "error": str(error),
                    "latency_ms": elapsed_ms,
                    "resolved_args": None,
                    "output": err_output,
                }
            )
            if not (step.continue_on_error or effective_coe):
                halted_by = sid
            continue

        if not cond_ok:
            elapsed_ms = round((perf_counter() - step_started) * 1000.0, 3)
            skipped += 1
            context["steps"][sid] = {"status": "skipped", "ok": False, "output": None, "latency_ms": elapsed_ms}
            trace_steps.append(
                {
                    "id": step.id,
                    "tool": step.tool,
                    "description": step.description,
                    "depends_on": deps,
                    "level": level,
                    "when": step.when,
                    "condition_result": False,
                    "status": "skipped",
                    "skip_reason": "condition not met",
                    "latency_ms": elapsed_ms,
                    "resolved_args": None,
                    "output": None,
                }
            )
            continue

        try:
            resolved_args = interpolate_value(step.args, context)
            if not isinstance(resolved_args, dict):
                raise PipelineInterpolationError("Resolved step 'args' must be a JSON object.")
        except PipelineInterpolationError as error:
            elapsed_ms = round((perf_counter() - step_started) * 1000.0, 3)
            failed += 1
            err_output = {"ok": False, "error": str(error)}
            context["steps"][sid] = {"status": "error", "ok": False, "output": err_output, "latency_ms": elapsed_ms}
            trace_steps.append(
                {
                    "id": step.id,
                    "tool": step.tool,
                    "description": step.description,
                    "depends_on": deps,
                    "level": level,
                    "when": step.when,
                    "condition_result": True,
                    "status": "error",
                    "error": str(error),
                    "latency_ms": elapsed_ms,
                    "resolved_args": None,
                    "output": err_output,
                }
            )
            if not (step.continue_on_error or effective_coe):
                halted_by = sid
            continue

        output = registry.call(step.tool, resolved_args)
        elapsed_ms = round((perf_counter() - step_started) * 1000.0, 3)
        step_ok = bool(output.get("ok", False))
        status = "ok" if step_ok else "error"
        if step_ok:
            succeeded += 1
        else:
            failed += 1
            if not (step.continue_on_error or effective_coe):
                halted_by = sid

        context["steps"][sid] = {"status": status, "ok": step_ok, "output": output, "latency_ms": elapsed_ms}
        entry: dict[str, Any] = {
            "id": step.id,
            "tool": step.tool,
            "description": step.description,
            "depends_on": deps,
            "level": level,
            "when": step.when,
            "condition_result": True,
            "status": status,
            "latency_ms": elapsed_ms,
            "resolved_args": resolved_args,
            "output": output,
        }
        if not step_ok and output.get("error"):
            entry["error"] = str(output["error"])
        trace_steps.append(entry)

    total_latency_ms = round((perf_counter() - pipeline_started) * 1000.0, 3)
    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    return {
        "ok": failed == 0,
        "valid": True,
        "dry_run": False,
        "pipeline": plan.name,
        "description": plan.description,
        "started_at": started_at,
        "finished_at": finished_at,
        "total_latency_ms": total_latency_ms,
        "execution_order": plan.execution_order,
        "levels": plan.levels,
        "summary": {
            "total": len(trace_steps),
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped,
        },
        "steps": trace_steps,
    }


def load_pipeline_spec(path: Path) -> dict[str, Any]:
    """Load and parse a JSON pipeline specification from disk."""

    raw = path.read_text(encoding="utf-8-sig")
    try:
        parsed = json.loads(raw)
    except ValueError as error:
        raise PipelineValidationError(f"Invalid pipeline JSON in {path}: {error}") from error
    if not isinstance(parsed, dict):
        raise PipelineValidationError(f"Pipeline JSON in {path} must be an object.")
    return parsed
