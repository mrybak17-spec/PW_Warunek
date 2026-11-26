# =======================================================================
#                                  IMPORTS
# =======================================================================
import re
from functools import lru_cache

from sqlalchemy.engine.base import Engine

from core.database import retrieve_all_classes

# =======================================================================
#                                  CONFIG
# =======================================================================

MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"

# A message with none of these word beginnings (or class names) never reaches the model.
TOPIC_WORDS = ("help", "class", "reserv", "book", "cancel", "term", "room", "schedul", "exam", "time", "when", "where")

PROMPT = """Classify the message of a student talking to a class booking assistant.
Reply with exactly one word:
LIST - the student asks about their classes (which, when, where, status, what is available)
HELP - the student asks what the assistant can do
OFF_TOPIC - anything else

Message: can you tell me what classes do i have? -> LIST
Message: when is my physics? -> LIST
Message: am i booked for calculus? -> LIST
Message: what can you do for me? -> HELP
Message: who is the president of the usa? -> OFF_TOPIC
Message: tell me a joke -> OFF_TOPIC
Message: {text} ->"""

# =======================================================================
#                                  LLM
# =======================================================================


@lru_cache(maxsize=1)
def _get_chat():
    print("(loading the language model, this happens once...)")
    from langchain_huggingface import ChatHuggingFace, HuggingFacePipeline

    llm = HuggingFacePipeline.from_model_id(
        model_id=MODEL_NAME,
        task="text-generation",
        pipeline_kwargs={"max_new_tokens": 5, "do_sample": False, "return_full_text": False},
    )
    return ChatHuggingFace(llm=llm)


def classify(eng: Engine, text: str) -> str:
    """Returns LIST, HELP or OFF_TOPIC. The model only picks a label, it never answers or changes anything."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    names = {c.name.lower() for c in retrieve_all_classes(eng)}
    if not any(w.startswith(TOPIC_WORDS) or w in names for w in words):
        return "OFF_TOPIC"

    from langchain_core.messages import HumanMessage

    reply = str(_get_chat().invoke([HumanMessage(content=PROMPT.format(text=text))]).content).upper()
    for label in ("LIST", "HELP"):
        if label in reply:
            return label
    return "OFF_TOPIC"