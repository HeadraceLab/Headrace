"""The finding of a layer rule carries its pair of layers (wish W8, ruling B1), and no output of the finding changes:
the violation's fields and attributes are those of today, the message equals its text, and the answers that hand on a
violation's attributes (enforcement_check, safe_write) hold the six keys of today. The project is that of
test_cli_check_counts.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import pickle

from headrace.checkers.layer_pair import LayerMessage, layer_pair
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace

from test_cli_check_counts import PROJECT, _write


def test_the_layer_finding_carries_its_pair_and_keeps_its_fields(tmp_path):
    """The layer-rule finding carries (source layer, target layer); the package-rule finding carries nothing; the
    violation's fields and its __dict__ are those of today, with its rule (the designer's answer 2). Mutant: the producer
    gives the plain message"""
    root = _write(tmp_path, PROJECT)
    guard = Headrace(str(root))
    found = guard.check_file("app/services/svc.py").violations
    layer = [v for v in found if "layer on the" in v.message]
    package = [v for v in found if "must not import the package" in v.message]
    assert len(layer) == 1 and len(package) == 1
    assert layer[0].message.layers == ("services", "views")
    assert getattr(package[0].message, "layers", None) is None
    assert sorted(layer[0].__dict__) == ["file", "line", "message", "rule_id", "rule_source", "severity", "suggestion",
                                         "type"]
    assert layer[0].message == "dependency from the 'services' layer on the 'views' layer is forbidden (from app.views import page)"
    assert json.dumps(layer[0].__dict__) == json.dumps({**layer[0].__dict__, "message": str(layer[0].message)})


def test_enforcement_check_answers_keep_the_violation_keys(tmp_path):
    """The answer of enforcement_check (which hands on each violation's __dict__) holds the six keys of today and the
    rule's two (the designer's answer 2). Mutant: the pair attached to the violation itself as an attribute"""
    root = _write(tmp_path, PROJECT)
    content = (root / "app/views/page.py").read_text(encoding="utf-8")
    outcome = EnforcementLayer(str(root)).check_before_write("app/views/page.py", content)
    keys = [sorted(item) for item in outcome.violations if "layer on the" in item["message"]]
    assert keys == [["file", "line", "message", "rule_id", "rule_source", "severity", "suggestion", "type"]]


def test_the_pair_survives_a_pickle():
    """A message pickled and read back keeps its pair. Mutant: no __reduce__ of its own"""
    message = pickle.loads(pickle.dumps(LayerMessage("dependency from x", ("a", "b"))))
    assert message == "dependency from x" and message.layers == ("a", "b")
    assert layer_pair(type("V", (), {"message": message})()) == ("a", "b")
