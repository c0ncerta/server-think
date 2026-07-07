from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


class _FakeOp:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def execute(self, sql: str) -> None:
        self.calls.append(sql)


def _load_migration_module():
    path = Path(__file__).resolve().parents[1] / 'alembic' / 'versions' / '0016_seed_bankroll.py'
    spec = spec_from_file_location('migration_0016_seed_bankroll', path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bankroll_seed_migration_upgrade_is_idempotent() -> None:
    module = _load_migration_module()
    fake_op = _FakeOp()
    module.op = fake_op

    module.upgrade()

    assert len(fake_op.calls) == 1
    sql = fake_op.calls[0]
    assert 'INSERT INTO bankroll' in sql
    assert "VALUES (1, 'EUR', 100.0)" in sql
    assert 'ON CONFLICT (id) DO NOTHING' in sql


def test_bankroll_seed_migration_downgrade_only_removes_seeded_default() -> None:
    module = _load_migration_module()
    fake_op = _FakeOp()
    module.op = fake_op

    module.downgrade()

    assert len(fake_op.calls) == 1
    sql = fake_op.calls[0]
    assert 'DELETE FROM bankroll' in sql
    assert "currency = 'EUR'" in sql
    assert 'units = 100.0' in sql
