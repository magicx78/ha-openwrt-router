"""Self-Healing 1.59.10: a refused preflight says which evidence is missing.

Acceptance run 5 (2026-12-08): about five minutes after a Home Assistant
restart the first "start preflight" on a dnsmasq proposal was refused with
409 ``nothing_executable``; a minute later the same click went through. The
cause: network diagnostics measure the internet first one interval (300 s)
after the start (``diag_runtime`` schedules the periodic job with
``first_delay=interval``), and until then Playbook A cannot measure the
outside healthy, so the cause stays unknown and no restart is proposed. The
refusal named none of that.

Now the source names the missing evidence (``netdiag_not_measured`` while the
module runs without a fresh measurement, ``netdiag_not_running`` without the
module). The check itself is unchanged: without the measurement there is no
candidate and the request is still refused.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_heal_c2_executor import ADMIN, SESSION, Flow, opened
from test_heal_c2i_live_facts import (
    Live,
    core,
    disk,
    disks,
    dnsmasq_fails,
    live,
    ni_disks,
    quiet_security,
)

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_views as hviews
from custom_components.openwrt_router.diag_model import ProbeOutcome

__all__ = [  # fixtures used here
    "core",
    "disk",
    "disks",
    "live",
    "ni_disks",
    "opened",
    "quiet_security",
]


def _reason(live: Live) -> tuple[Any, str | None]:
    """The candidate of the dnsmasq record and the code the approval path
    refuses with (exactly what ``async_request_preflight`` asks)."""
    [record] = live.dns_records()
    source = he.MemoryExecutionSource()
    candidate = source.candidate(live.engine, record)
    return candidate, live.engine._no_candidate_reason(source, record)


@pytest.mark.usefixtures("quiet_security")
async def test_right_after_a_restart_the_refusal_names_the_missing_measurement(
    live: Live,
) -> None:
    """Run 5 replayed: proposal there, no HA round yet -> refused, and the
    refusal says the measurement of network diagnostics is missing; after
    the first round the same record has its candidate."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    candidate, why = _reason(live)
    assert candidate is None  # the check is not loosened
    assert why == he.BLOCK_NETDIAG_PENDING == "netdiag_not_measured"
    # the first periodic round of the diagnostics module arrives
    live.internet()
    candidate, why = _reason(live)
    assert candidate is not None
    assert candidate.action.action_type == "service.restart"
    assert why is None
    assert he.WRITE_PATH_RELEASED is False


@pytest.mark.usefixtures("quiet_security")
async def test_without_the_diagnostics_module_the_refusal_says_so(
    live: Live,
) -> None:
    live.as_ap()
    await dnsmasq_fails(live)
    candidate, why = _reason(live)
    assert candidate is None
    assert why == he.BLOCK_NETDIAG_OFF == "netdiag_not_running"


@pytest.mark.usefixtures("quiet_security")
async def test_a_measured_outside_fault_keeps_the_generic_refusal(
    live: Live,
) -> None:
    """The internet measured failing is a measurement: the cause lies
    outside, nothing to wait for (the generic ``nothing_executable``)."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet(ProbeOutcome.TIMEOUT)
    candidate, why = _reason(live)
    assert candidate is None
    assert why is None


@pytest.mark.parametrize("code", ["netdiag_not_measured", "netdiag_not_running"])
async def test_the_missing_evidence_reaches_the_route(
    disks: Any, opened: None, code: str
) -> None:
    """The flow passes the source's code on (else the generic one) and the
    route answers 409 with it as the reason (machine readable)."""
    flow = await Flow().start()
    flow.source.candidate_action = None
    flow.source.refusal = lambda _engine, _record: code
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert (result.ok, result.code) == (False, code)
    err = hviews._refusal(result.code)
    assert (err.status, err.code, err.reason) == (409, "refused", code)
