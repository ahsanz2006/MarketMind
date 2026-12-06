import json

import pytest

from equity.core.errors import EquityError
from equity.ml.registry import Registry


def test_shadow_promotion_rollback_preserves_approval_and_verifies_hash(tmp_path):
    registry = Registry(tmp_path)
    one = registry.save({"synthetic": 1}, {"purpose": "SYNTHETIC lifecycle fixture"})
    two = registry.save({"synthetic": 2}, {"purpose": "SYNTHETIC lifecycle fixture"})
    registry.activate_shadow(one, "synthetic-operator", "Initial research candidate")
    registry.activate_shadow(two, "synthetic-operator", "Second research candidate")
    assert registry.shadow()[0]["synthetic"] == 2
    registry.rollback_shadow("synthetic-operator", "Synthetic rollback test")
    artifact, manifest = registry.shadow()
    assert artifact["synthetic"] == 1 and manifest["approved"] is False
    assert len(list((tmp_path / "audit").glob("*.json"))) == 3
    pointer = json.loads((tmp_path / "shadow.json").read_text())
    pointer["sha256"] = "0" * 64
    (tmp_path / "shadow.json").write_text(json.dumps(pointer))
    with pytest.raises(EquityError, match="checksum"):
        registry.shadow()
