from m2a.lint import lint, load_rules
from m2a.spec import Part, Line

RULES = load_rules()


def ids(part):
    return {f.rule for f in lint([part], RULES)}


def good_part(**kw):
    base = dict(id="p1", duration_s=10, characters={"kai": "x", "miharu": "y"},
                on_screen=["kai"], refs=["a.png"],
                prompt="[Shot 1] Kai walks into the station. [Shot 2] Kai looks up.",
                dialogue=[Line("kai", "...", "ja")], subs_en=["..."])
    base.update(kw)
    return Part(**base)


def test_clean_part_passes():
    assert ids(good_part()) == set()


def test_absent_character_named():
    p = good_part(prompt="[Shot 1] Kai waits for Miharu.")
    assert "absent-character" in ids(p)


def test_english_dialogue_flagged():
    p = good_part(dialogue=[Line("kai", "hello", "en")])
    assert "japanese-dialogue" in ids(p)


def test_subs_count_mismatch_warns():
    for p in (good_part(subs_en=[]), good_part(dialogue=[])):
        assert [(f.rule, f.level) for f in lint([p], RULES)] == [("subs-count", "WARN")]


def test_missing_character_ref_is_error():
    p = good_part(on_screen=["kai", "miharu"])
    assert [(f.rule, f.level) for f in lint([p], RULES)] == [("character-refs", "ERROR")]


def test_too_many_shots():
    p = good_part(prompt=" ".join(f"[Shot {i}] Kai turns." for i in range(1, 8)))
    assert "shot-length" in ids(p)


def test_too_many_refs():
    p = good_part(refs=[f"{i}.png" for i in range(10)])
    assert "max-refs" in ids(p)


def test_forbidden_phrase():
    p = good_part(prompt="[Shot 1] Kai jumps in slow motion.")
    assert "slow-motion" in ids(p)
