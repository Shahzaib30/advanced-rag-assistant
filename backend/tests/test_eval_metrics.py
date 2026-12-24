from app.schemas import Chunk
from evals.metrics import answer_is_correct, evidence_rank, is_self_contained


def chunk(text, section=""):
    return Chunk(id=text, text=text, document="d", section=section)


def test_evidence_rank_is_the_position_that_completes_the_evidence():
    chunks = [chunk("nothing"), chunk("price is $5"), chunk("open at 3")]
    assert evidence_rank(chunks, ["$5"]) == 2
    assert evidence_rank(chunks, ["$5", "open at 3"]) == 3
    assert evidence_rank(chunks, ["missing"]) is None


def test_self_contained_needs_fact_and_subject_in_the_same_chunk():
    assert is_self_contained([chunk("price is $5", section="Lookout")], ["$5"], "Lookout")
    assert not is_self_contained([chunk("The Lookout"), chunk("price is $5")], ["$5"], "Lookout")


def test_answer_must_match_every_pattern():
    case = {"type": "single", "answer": ["Tuesday", "Thursday"]}
    assert answer_is_correct(case, "On tuesdays and Thursdays.")
    assert not answer_is_correct(case, "On Tuesdays.")


def test_unanswerable_question_needs_a_refusal():
    case = {"type": "unanswerable", "answer": []}
    assert answer_is_correct(case, "I don’t have that information.")
    assert not answer_is_correct(case, "Yes, the pool is heated.")
