"""Short conversation titles for the admin dashboard."""

import logging

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)

TITLE_PROMPT = """Write a 2 to 4 word title saying what the visitor asked about in this support conversation.
Use only names and topics that appear in the conversation. Never invent a name.
Reply with the title only."""
MAX_TITLE_LENGTH = 60


def generate_title(llm: BaseChatModel, history: list[dict]) -> str:
    conversation = "\n".join(f"{message['role']}: {message['content']}" for message in history[:6])
    title = ""
    try:
        title = llm.invoke([SystemMessage(TITLE_PROMPT), HumanMessage(conversation)]).text.strip().strip("\"'*.")
    except Exception:
        logger.warning("Title generation failed; using the first question", exc_info=True)
    return (title or history[0]["content"])[:MAX_TITLE_LENGTH]
