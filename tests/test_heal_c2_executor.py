"""Self-Healing, package C2-D1: the executor up to the router call.

The write path stays switched off in production (``WRITE_PATH_AVAILABLE``
and ``EXECUTABLE_IN_RELEASE`` unchanged); only a switch of the test
environment opens it here.

Covered here:

* review of C2-C, P2-2: maintenance, breaker and concurrent repair take the
  stricter of engine and facts source;

Router names are roles; no address, hostname or client name.
"""

from __future__ import annotations

import dataclasses

import pytest
from test_heal_engine_v1530 import World, world
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import GOOD_CONTEXT

from custom_components.openwrt_router import heal_engine as he

__all__ = ["disks", "world"]  # fixtures used here


# --- P2-2: the stricter of engine and source -------------------------------------------


class Says:
    """A facts source that states the three blocking flags."""

    def __init__(self, value: bool | None) -> None:
        self.value = value

    def facts(self, context: he.DecisionContext) -> he.HealFacts:
        return he.HealFacts(
            context=dataclasses.replace(
                GOOD_CONTEXT,
                in_maintenance=self.value,
                breaker_open=self.value,
                concurrent_repair=self.value,
            )
        )


@pytest.mark.parametrize(
    ("engine", "source", "expected"),
    [
        (False, True, True),  # the source adds a block: it stands
        (None, True, True),
        (True, False, True),  # the source cannot lift the engine's block
        (True, None, True),
        (False, False, False),
        (False, None, False),  # a silent source changes nothing
        (None, False, None),  # unknown stays unknown, never "clear"
        (None, None, None),
    ],
)
def test_the_stricter_flag_of_engine_and_source(
    engine: bool | None, source: bool | None, expected: bool | None
) -> None:
    assert he._stricter(engine, source) is expected


async def test_a_source_block_is_not_overwritten_by_the_engine(
    world: World,
) -> None:
    engine = await world.start(decider=he.PolicyDecider())
    world.open("inc-1")
    [record] = world.records()
    context = dataclasses.replace(
        engine.context_for(record),
        in_maintenance=False,
        maintenance_known=True,
        concurrent_repair=False,
    )
    assert context.concurrent_repair is False
    decider = he.PolicyDecider(Says(True))
    inp = decider.decision_input(context, decider._facts(context))
    assert inp.context.in_maintenance is True
    assert inp.context.concurrent_repair is True
    assert inp.context.breaker_open is True
    # and a source saying "clear" never lifts an engine block
    blocked = dataclasses.replace(context, in_maintenance=True, concurrent_repair=True)
    decider = he.PolicyDecider(Says(False))
    inp = decider.decision_input(blocked, decider._facts(blocked))
    assert inp.context.in_maintenance is True
    assert inp.context.concurrent_repair is True
