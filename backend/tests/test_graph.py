import asyncio

from app.graph import build_graph
from app.schemas import Lead
from tests.fakes import FakeLeadStore, FakeRetriever, broken_model, model


def run(llm, question, history=(), retriever=None, leads=None):
    graph = build_graph(llm, retriever or FakeRetriever(), leads or FakeLeadStore())

    async def collect():
        state = {"session_id": "s", "question": question, "history": list(history)}
        return [event async for event in graph.astream(state, stream_mode="custom")]

    return asyncio.run(collect())


def answer(events):
    return "".join(e["text"] for e in events if e["type"] == "token")


def sources(events):
    return [s for e in events if e["type"] == "sources" for s in e["sources"]]


HISTORY = [
    {"role": "user", "content": "Tell me about the Pine Suite"},
    {"role": "assistant", "content": "It is a one-bedroom cabin."},
]


def test_greeting_is_answered_without_searching():
    retriever = FakeRetriever()
    events = run(model(), "Hi there!", retriever=retriever)
    assert answer(events)
    assert retriever.queries == []


def test_greeting_followed_by_a_question_is_searched():
    retriever = FakeRetriever()
    run(model("3 PM [1]"), "Hi, what time is check-in?", retriever=retriever)
    assert retriever.queries == ["Hi, what time is check-in?"]


def test_question_sent_together_with_contact_details_is_still_answered():
    leads = FakeLeadStore()
    llm = model('{"name": "John Smith", "check_in_date": null}', "Check-in is at 3:00 PM [1].")
    events = run(llm, "My name is John Smith, john@x.com. What time is check-in?", leads=leads)
    assert answer(events) == "Check-in is at 3:00 PM [1]."
    assert leads.lead == Lead(name="John Smith", email="john@x.com")


def test_followup_is_rewritten_before_searching():
    retriever = FakeRetriever()
    run(model("How much is the Pine Suite?", "$250"), "how much is it?", HISTORY, retriever)
    assert retriever.queries == ["How much is the Pine Suite?"]


def test_first_question_is_searched_as_written():
    retriever = FakeRetriever()
    run(model("ok"), "Do you allow dogs?", retriever=retriever)
    assert retriever.queries == ["Do you allow dogs?"]


def test_answer_arrives_in_several_pieces():
    events = run(model("Check-in is at 3 PM"), "What time is check-in?")
    assert len([e for e in events if e["type"] == "token"]) > 1


def test_only_cited_sources_are_returned():
    events = run(model("Dogs under 50 lbs are fine [2]. Also [9]."), "Do you allow dogs?")
    assert [(s["number"], s["section"]) for s in sources(events)] == [(2, "Pets")]


def test_uncited_answer_has_no_sources():
    assert sources(run(model("I don't have that information."), "Do you have a helipad?")) == []


def test_retrieved_text_reaches_the_prompt():
    llm = model("ok")
    run(llm, "What time is check-in?")
    assert "[1]" in llm.prompts[-1][0].content and "Check-in begins at 3:00 PM." in llm.prompts[-1][0].content


def test_failed_lead_save_does_not_block_the_answer_or_claim_success():
    llm = model('{"name": "Sara", "check_in_date": null}', "3 PM")
    events = run(llm, "Sara, sara@x.com, check-in time?", leads=FakeLeadStore(fail=True))
    assert answer(events) == "3 PM"
    assert "have been saved" not in llm.prompts[-1][0].content


def test_saved_lead_tells_the_model_what_is_still_missing():
    llm = model('{"name": "Sara", "check_in_date": null}', "ok")
    run(llm, "Sara, sara@x.com, check-in time?")
    system = llm.prompts[-1][0].content
    assert "have been saved" in system and "check-in date" in system


def test_generation_errors_propagate_to_the_caller():
    try:
        run(broken_model(), "What time is check-in?")
    except RuntimeError:
        return
    raise AssertionError("expected the model error to reach the API layer")


def test_helper_model_does_the_side_work_and_the_main_model_answers():
    llm, retriever = model("Two [1]."), FakeRetriever()
    helper = model('{"name": "Sara", "check_in_date": null}', "How many Pine Suites are there?")
    graph = build_graph(llm, retriever, FakeLeadStore(), helper_llm=helper)

    async def collect():
        state = {"session_id": "s", "question": "Sara, sara@x.com. how many are there?", "history": HISTORY}
        return [event async for event in graph.astream(state, stream_mode="custom")]

    assert answer(asyncio.run(collect())) == "Two [1]."
    assert retriever.queries == ["How many Pine Suites are there?"]


def test_failed_rewrite_searches_the_message_as_written():
    retriever = FakeRetriever()
    graph = build_graph(model("ok"), retriever, FakeLeadStore(), helper_llm=broken_model())

    async def collect():
        state = {"session_id": "s", "question": "how much is it?", "history": HISTORY}
        return [event async for event in graph.astream(state, stream_mode="custom")]

    assert answer(asyncio.run(collect())) == "ok"
    assert retriever.queries == ["how much is it?"]
