"""Small in-memory stand-ins for the network-bound parts of the app."""

from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.schemas import Chunk


class RecordingModel(GenericFakeChatModel):
    """Replays canned replies and remembers the prompts it was sent."""

    prompts: list = []

    def _generate(self, messages, *args, **kwargs):
        self.prompts.append(messages)
        return super()._generate(messages, *args, **kwargs)


class BrokenModel(GenericFakeChatModel):
    def _generate(self, *args, **kwargs):
        raise RuntimeError("secret-provider-detail")


def model(*replies: str) -> RecordingModel:
    return RecordingModel(messages=iter([AIMessage(content=r) for r in replies]), prompts=[])


def broken_model() -> BrokenModel:
    return BrokenModel(messages=iter([]))


class FakeRetriever:
    def __init__(self, chunks=None):
        self.chunks = (
            chunks
            if chunks is not None
            else [
                Chunk(id="a", text="Check-in begins at 3:00 PM.", document="info.txt", section="Arrival"),
                Chunk(id="b", text="Dogs under 50 lbs are permitted.", document="info.txt", section="Pets"),
            ]
        )
        self.queries: list[str] = []

    def search(self, query: str):
        self.queries.append(query)
        return self.chunks


class FakeLeadStore:
    def __init__(self, existing=None, fail=False):
        self.lead = existing
        self.fail = fail

    def get_lead(self, session_id):
        return self.lead

    def upsert_lead(self, session_id, lead, message):
        if self.fail:
            raise RuntimeError("database down")
        self.lead = lead
