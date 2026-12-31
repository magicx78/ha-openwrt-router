"""Die bestehenden Q2-Prüfungen mit je 20 Durchläufen wiederholen."""
import test_background_leftovers_q2 as q2
from test_background_leftovers_q2 import disks  # noqa: F401

async def test_reload_20(monkeypatch, disks, tmp_path):
    monkeypatch.setattr(q2, "ROUNDS", 20)
    await q2.test_reload_again_and_again_adds_nothing(disks, tmp_path)

async def test_unload_20(monkeypatch, disks, tmp_path):
    monkeypatch.setattr(q2, "ROUNDS", 20)
    await q2.test_last_unload_again_and_again_leaves_nothing(disks, tmp_path)
