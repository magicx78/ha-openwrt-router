"""Self-Healing C2-G: the list of codes the tab must put into words.

``shCodes.json`` (next to ``shTexts.ts``) lists every check id and reason
code the backend can hand the Self-Healing tab, read from the SOURCE, not
from the texts that already exist:

* ``check``: ``heal_preflight.PREFLIGHT_CHECK_IDS``;
* ``preflight``: every reason code ``heal_preflight`` writes into a check
  result (``_Tally.fail/unk/result``, ``_res``, ``_na``, ``unknown()``, a
  local ``fail()``, ``reason=``, ``(ok, "code")`` returns, the fallbacks of
  ``x or "code"`` and both arms of ``a if c else b``, assignments to
  ``reason``/``code``, the code column of ``for name, code in ((…), …)``
  loops and plain ``return "code"``), found by walking the module's
  syntax tree; f-string codes become ``patterns``
  (``capability_unavailable:{cap}`` -> prefix ``capability_unavailable:``);
* ``escalation``: the kinds, breaker phases, hold reasons, outcome causes
  (``outcome_<event>``) and the fleet's failure reason of
  ``heal_escalation``;
* ``auto``: the reasons and dry-run answers of ``heal_auto``;
* ``route``: the error codes and 400 reasons of ``heal_views``, the plan
  blockers (``BLOCK_*``) and every code the engine's write flow answers
  with (``_flow_refused``, ``FlowResult(code=…)``, the refusals of its
  admin checks and the end reasons of reject/cancel/escalate).

The frontend test ``shTexts.test.mjs`` then demands a German text for each
of them. Regenerate after adding a code::

    SH_WRITE_FIXTURE=1 python -m pytest tests/test_sh_codes_c2g.py
"""

from __future__ import annotations

import ast
import json
import os
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from custom_components.openwrt_router import heal_auto as ha
from custom_components.openwrt_router import heal_escalation as hes
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_policy as hp
from custom_components.openwrt_router import heal_preflight as hpf

PKG = Path(__file__).parents[1] / "custom_components/openwrt_router"
CODES = PKG / "frontend/topology/src/enterprise/selfhealing/shCodes.json"
_CODE = re.compile(r"^[a-z][a-z0-9_]*$")


class _Codes:
    """Codes and f-string patterns found in expressions."""

    def __init__(self, consts: dict[str, str]) -> None:
        self.consts = consts
        self.codes: set[str] = set()
        self.patterns: set[tuple[str, str]] = set()

    def expr(self, node: ast.AST | None) -> None:
        if node is None:
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _CODE.match(node.value):
                self.codes.add(node.value)
        elif isinstance(node, ast.Name) and node.id in self.consts:
            self.codes.add(self.consts[node.id])
        elif isinstance(node, ast.JoinedStr):
            parts = node.values
            prefix = parts[0].value if isinstance(parts[0], ast.Constant) else ""
            suffix = parts[-1].value if isinstance(parts[-1], ast.Constant) else ""
            if len(parts) > 1 or not (prefix or suffix):
                self.patterns.add((str(prefix), str(suffix) if len(parts) > 1 else ""))
        elif isinstance(node, ast.BoolOp):
            for value in node.values:
                self.expr(value)
        elif isinstance(node, ast.IfExp):
            self.expr(node.body)
            self.expr(node.orelse)
        elif isinstance(node, ast.Call) and _name(node.func) == "_code":
            for arg in node.args:
                self.expr(arg)


def _name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _tree(module: str) -> ast.Module:
    return ast.parse((PKG / module).read_text(encoding="utf-8"))


def _constants(tree: ast.Module) -> dict[str, str]:
    """Module-level ``NAME: Final = "code"`` / ``NAME = "code"``."""
    out: dict[str, str] = {}
    for node in tree.body:
        target, value = None, None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        if (
            isinstance(target, ast.Name)
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
        ):
            out[target.id] = value.value
    return out


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield node


def _arg(call: ast.Call, index: int, keyword: str) -> ast.AST | None:
    if len(call.args) > index:
        return call.args[index]
    for kw in call.keywords:
        if kw.arg == keyword:
            return kw.value
    return None


def _code_returns(tree: ast.AST, found: _Codes) -> None:
    """``return ok, "code"`` / ``return None, "code"`` (2-tuples)."""
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Tuple)
            and len(node.value.elts) == 2
        ):
            found.expr(node.value.elts[1])


_CODE_NAMES = ("reason", "code", "cause")


def _is_code_name(name: str) -> bool:
    return name in _CODE_NAMES or name.endswith(("_reason", "_code"))


def _code_assigns(tree: ast.AST, found: _Codes) -> None:
    """``reason = …`` / ``code = …`` (also ``x_reason``, walrus, annotated)."""
    for node in ast.walk(tree):
        targets: list[ast.AST] = []
        value: ast.AST | None = None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)):
            targets, value = [node.target], node.value
        for target in targets:
            if isinstance(target, ast.Name) and _is_code_name(target.id):
                found.expr(value)


def _code_loops(tree: ast.AST, found: _Codes) -> None:
    """``for name, code in (("a", "code_a"), …)``: the element at the
    position of a target named like a code."""
    for node in ast.walk(tree):
        if not isinstance(node, (ast.For, ast.AsyncFor)):
            continue
        if not isinstance(node.target, ast.Tuple) or not isinstance(
            node.iter, (ast.Tuple, ast.List)
        ):
            continue
        slots = [
            i
            for i, t in enumerate(node.target.elts)
            if isinstance(t, ast.Name) and _is_code_name(t.id)
        ]
        for row in node.iter.elts:
            if isinstance(row, ast.Tuple) and len(row.elts) == len(node.target.elts):
                for i in slots:
                    found.expr(row.elts[i])


# functions whose string return is NOT a reason code
_NOT_CODE_RETURNS = {
    # the name of a broken limits field (raises ValueError), never a check reason
    "_limits_problem",
}


def _string_returns(tree: ast.AST, found: _Codes) -> None:
    """``return "code"``: a helper that answers with a reason code."""
    skip: set[int] = set()
    for fn in ast.walk(tree):
        if (
            isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
            and fn.name in _NOT_CODE_RETURNS
        ):
            skip |= {id(n) for n in ast.walk(fn)}
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if (
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            found.expr(node.value)


# engine functions whose string return is a reason the tab shows
_ENGINE_REASON_RETURNS = {
    # the last check right before the router call (refusal reason)
    "_call_gate",
}


def preflight_codes() -> tuple[set[str], set[tuple[str, str]]]:
    tree = _tree("heal_preflight.py")
    found = _Codes(_constants(tree))
    # call name -> (position, keyword) of its reason argument
    reason_args = {
        "fail": (0, "code"),
        "unk": (0, "code"),
        "unknown": (0, "reason"),
        "_res": (3, "reason"),
        "_na": (1, "reason"),
        "result": (2, "pass_reason"),
    }
    for call in _calls(tree):
        name = _name(call.func)
        if name in reason_args:
            found.expr(_arg(call, *reason_args[name]))
        for kw in call.keywords:
            if kw.arg == "reason":
                found.expr(kw.value)
    _code_returns(tree, found)
    _code_assigns(tree, found)
    _code_loops(tree, found)
    _string_returns(tree, found)
    return found.codes, found.patterns


def route_codes() -> tuple[set[str], set[tuple[str, str]]]:
    views = _tree("heal_views.py")
    found = _Codes(_constants(views))
    for node in ast.walk(views):
        # the error codes the routes answer with
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id in ("_MESSAGES", "_NOT_FOUND")
            and isinstance(node.value, ast.Dict)
        ):
            for key in node.value.keys:
                found.expr(key)
    for call in _calls(views):
        name = _name(call.func)
        if name == "RequestError":
            found.expr(_arg(call, 1, "code"))
            for kw in call.keywords:
                if kw.arg == "reason":
                    found.expr(kw.value)
        elif name == "_bad":
            found.expr(_arg(call, 1, "reason"))
    _code_loops(views, found)
    found.codes.add("invalid")  # _bad's default reason
    engine = _tree("heal_engine.py")
    consts = _constants(engine)
    found.consts = consts
    for key, value in consts.items():
        if key.startswith("BLOCK_"):
            found.codes.add(value)
    found.codes.add(consts["SUPERSEDED"])
    for call in _calls(engine):
        name = _name(call.func)
        if name == "_flow_refused":
            found.expr(_arg(call, 0, "code"))
        elif name == "FlowResult":
            found.expr(_arg(call, 1, "code"))
        elif name == "_async_admin_end":
            found.expr(_arg(call, 5, "reason"))
        elif name in ("_cancel", "_end_preflight"):
            # the end reason written into the record's history
            found.expr(_arg(call, 1, "reason"))
    for node in ast.walk(engine):
        if isinstance(node, ast.AsyncFunctionDef) and node.name in (
            "_admin",
            "_admin_session",
        ):
            _code_returns(node, found)
    _code_loops(engine, found)
    _code_assigns(engine, found)
    # the engine's other string returns are counters and submit outcomes
    # (_entry_usable, _detect); only these answer with a reason the tab shows
    for node in ast.walk(engine):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in _ENGINE_REASON_RETURNS
        ):
            _string_returns(node, found)
    return found.codes, found.patterns


def escalation_codes() -> set[str]:
    out: set[str] = set()
    out |= {k.value for k in hes.EscalationKind}
    out |= {p.value for p in hes.BreakerPhase}
    out |= {r.value for r in hm.HoldReason}
    out |= {f"outcome_{e.value}" for e in hp.OutcomeEvent}
    out.add(hes.FLEET_FAILURES_REASON)
    return out


def build() -> dict[str, Any]:
    pre, pre_patterns = preflight_codes()
    route, route_patterns = route_codes()
    patterns: Iterable[tuple[str, str]] = sorted(pre_patterns | route_patterns)
    return {
        "_comment": "generated by tests/test_sh_codes_c2g.py, do not edit",
        "check": list(hpf.PREFLIGHT_CHECK_IDS),
        "preflight": sorted(pre),
        "escalation": sorted(escalation_codes()),
        "route": sorted(route),
        "patterns": [{"prefix": p, "suffix": s} for p, s in patterns],
        # docs section 19: why the automatic asks, and the dry run's answers
        "auto": [*ha.REASONS, *sorted(ha.OUTCOMES)],
    }


def _dump(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def test_the_code_list_is_read_from_the_source() -> None:
    doc = build()
    # the extractor really finds the families the brief names
    assert len(doc["check"]) == 13
    assert len(doc["preflight"]) >= 80, len(doc["preflight"])
    for code in (
        "method_acl_blocked",
        "no_approval",
        "saved_config_is_running",
        # review of C2-G (P2-1): codes in for-tuples, assigns and plain returns
        "repair_on_related_router",
        "fleet_concurrency_reached",
        "incident_on_uplink",
        "dependants_degraded",
        "manual_recovery_needs_approval",
        "manual_recovery_needs_path",
        "router_not_registered",
        "acl_cache_shape_changed",
        "router_not_in_topology",
        "topology_unreadable",
    ):
        assert code in doc["preflight"], code
    assert "default" not in doc["preflight"]  # _limits_problem's field name
    for code in ("breaker_open", "half_open", "outcome_unknown", "fleet_failures"):
        assert code in doc["escalation"], code
    for code in (
        "write_path_not_released",
        "token_type_not_allowed",
        "binding_changed",
        "config_not_acknowledged",
        "rejected_by_admin",
        "actor_not_admin",
        "unknown_action",
        "missing",
        # review of C2-G (P2-1): the call gate's reasons and _cancel's end reasons
        "engine_stopped",
        "record_gone",
        "security_veto",
        "mode_changed",
        "failed_no_rollback",
    ):
        assert code in doc["route"], code
    for counter in ("created", "deduplicated", "skipped_router_disabled"):
        assert counter not in doc["route"], counter
    prefixes = {p["prefix"] for p in doc["patterns"]}
    assert "capability_unavailable:" in prefixes
    if os.environ.get("SH_WRITE_FIXTURE") == "1":
        CODES.write_text(_dump(doc), encoding="utf-8")
    assert CODES.read_text(encoding="utf-8") == _dump(doc), (
        "shCodes.json is not the current code list; regenerate it with "
        "SH_WRITE_FIXTURE=1 (see the module docstring)"
    )
