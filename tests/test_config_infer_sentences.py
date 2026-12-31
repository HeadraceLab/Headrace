"""The sentences on the names' layers live in config_infer_sentences (moved out of layer_graph_infer, which re-exports
them); forbid_nothing_step words the step from the comment's own line"""
import headrace.config_infer_sentences as sentences
import headrace.layer_graph_infer as graph

NAMES = ("GRAPH_DECLINED_CLAUSE", "NAMES_FORBID_NOTHING_COMMENT", "NAMES_FORBID_NOTHING_NOTE", "NAMES_FORBID_NOTHING_STEP",
         "NAMES_KEPT_COMMENT", "NAMES_KEPT_NOTE", "NAMES_KEPT_STEP", "kept_name_values", "kept_names_comment",
         "kept_names_step", "name_values", "replaced_name_values")


def test_layer_graph_infer_re_exports_the_sentences():
    assert [getattr(graph, name) is getattr(sentences, name) for name in NAMES] == [True] * len(NAMES)


def test_the_step_says_without_the_carve_out_where_the_comment_does():
    plain = sentences.NAMES_FORBID_NOTHING_COMMENT.format(layers="layers", names="services, models", forbid="forbid",
                                                          before="")
    carved = sentences.NAMES_FORBID_NOTHING_COMMENT.format(layers="layers", names="services, models", forbid="forbid",
                                                           before=sentences.CARVED_BEFORE)
    assert sentences.forbid_nothing_step(plain) == sentences.NAMES_FORBID_NOTHING_STEP.format(before="")
    assert sentences.forbid_nothing_step(carved) == sentences.NAMES_FORBID_NOTHING_STEP.format(
        before=" without the carve-out")
    assert sentences.forbid_nothing_step("layers: []\n") is None


def test_replaced_names_carry_the_clause_only_where_the_carve_out_changed_them():
    assert sentences.replaced_name_values({"replaced_name_layers": ["models"]})["before"] == ""
    assert sentences.replaced_name_values({"replaced_name_layers": ["services", "models"],
                                           "names_without_carve_out": ["services", "models"]})["before"] == (
        " without the carve-out")
    assert sentences.replaced_name_values({"declined": "x"}) is None
