import json

import pytest

from app.leads import extract_lead
from app.schemas import Lead
from tests.fakes import broken_model, model


def reply(**fields):
    return json.dumps({"name": None, "check_in_date": None, **fields})


def test_no_email_means_no_lead_and_no_model_call():
    llm = model()
    assert extract_lead(llm, ["I'm looking for a cabin in June"], None) is None
    assert llm.prompts == []


def test_extracts_name_and_date_alongside_the_email():
    llm = model(reply(name="John Smith", check_in_date="June 12"))
    lead = extract_lead(llm, ["My name is John Smith and my email is john@x.com. Arriving June 12."], None)
    assert lead == Lead(name="John Smith", email="john@x.com", check_in_date="June 12")


def test_name_the_visitor_never_wrote_is_dropped():
    lead = extract_lead(model(reply(name="Jane Doe")), ["reach me at sara@x.com"], None)
    assert lead == Lead(name=None, email="sara@x.com", check_in_date=None)


def test_json_wrapped_in_prose_or_code_fences_is_accepted():
    llm = model("Sure!\n```json\n" + reply(name="Sara") + "\n```")
    assert extract_lead(llm, ["Sara here, sara@x.com"], None).name == "Sara"


@pytest.mark.parametrize("llm", [broken_model(), model("not json"), model('{"name": ["x"]}')])
def test_email_is_kept_when_the_model_fails(llm):
    assert extract_lead(llm, ["I am interested, sara@x.com"], None) == Lead(email="sara@x.com")


def test_later_details_complete_an_existing_lead():
    known = Lead(name="Sara", email="sara@x.com")
    lead = extract_lead(model(reply(check_in_date="July 3")), ["Sara, sara@x.com", "I'd arrive July 3"], known)
    assert lead == Lead(name="Sara", email="sara@x.com", check_in_date="July 3")


def test_corrected_email_replaces_the_old_one():
    known = Lead(name="Sara", email="sara@x.con", check_in_date="July 3")
    lead = extract_lead(model(reply()), ["Sara, sara@x.con, July 3", "sorry, it's sara@x.com"], known)
    assert lead.email == "sara@x.com"


def test_complete_lead_costs_no_further_model_calls():
    known = Lead(name="Sara", email="sara@x.com", check_in_date="July 3")
    llm = model()
    assert extract_lead(llm, ["Sara, sara@x.com, July 3", "do you have wifi?"], known) == known
    assert llm.prompts == []


def test_missing_fields_are_listed_for_the_assistant():
    assert Lead(name="Sara", email="s@x.com").missing == ["check-in date"]
