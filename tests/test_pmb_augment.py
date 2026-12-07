from backend.retrieval.pmb_augment import phrase_covered_by_evidences, should_query_pmb_portal


def test_phrase_not_in_local_triggers_pmb():
    ev = [{"text": "Renan's pizza no decreto municipal"}]
    assert not phrase_covered_by_evidences("renan costa dos santos", ev)
    assert should_query_pmb_portal("renan costa dos santos", ev)


def test_phrase_in_local_skips_pmb():
    ev = [{"text": "Nome: Renan Costa dos Santos, matrícula 123"}]
    assert phrase_covered_by_evidences("renan costa dos santos", ev)
    assert not should_query_pmb_portal("renan costa dos santos", ev)