# =======================================================================
#                                  IMPORTS
# =======================================================================
import re
from pathlib import Path

from lark import Lark
from lark.exceptions import LarkError
from sqlalchemy.engine.base import Engine

from core.database import (
    User,
    book_class,
    retrieve_all_classes,
    retrieve_user_classes,
    unbook_class,
)

# =======================================================================
#                                  CONFIG
# =======================================================================

PARSER = Lark(
    (Path(__file__).parent.parent / "settings" / "grammar.txt").read_text(
        encoding="utf-8"
    ),
    start="start",
)

HELP_TEXT = """You can ask me:
  - "What are my classes?"   (your classes and their status)
  - "Reserve physics"        (book a class)
  - "Cancel physics"         (cancel a reservation)
You can also write naturally, e.g. "can you book me the calculus?".
Type 'end' to quit."""

REFUSAL = "Sorry, I can only help with your classes and reservations. Type 'help' to see what I can do."

BOOK_REPLIES = {
    "ok": "Done, the class is booked.",
    "already": "You have already booked this class.",
    "overlap": "That class overlaps with another class you have booked.",
    "not_assigned": "That class is not on your list.",
    "unknown": "I don't know that class.",
}

CANCEL_REPLIES = {
    "ok": "Done, the reservation is cancelled.",
    "not_booked": "You have not booked this class.",
    "not_assigned": "That class is not on your list.",
    "unknown": "I don't know that class.",
}

# Verbs that make a free-form message a booking request. The code checks them (not the LLM),
# so a misunderstood question can never change the database by accident.
ACTION_WORDS = {
    "reserve": "reserve_command", "book": "reserve_command", "register": "reserve_command",
    "enroll": "reserve_command", "sign": "reserve_command",
    "cancel": "cancel_command", "unreserve": "cancel_command", "unbook": "cancel_command",
    "drop": "cancel_command", "withdraw": "cancel_command",
}

# =======================================================================
#                                  UNDERSTANDING THE MESSAGE
# =======================================================================


def parse(text: str) -> tuple[str, list[str]] | None:
    """Step 1: the grammar. Returns (command, [class name]) or None."""
    try:
        tree = PARSER.parse(" ".join(text.lower().split()))
    except LarkError:
        return None
    command = tree.children[0]
    item = next(command.scan_values(lambda token: token.type == "ITEM"), None)
    return str(command.data), ([str(item)] if item else [])


def find_action(eng: Engine, text: str) -> tuple[str, list[str]] | None:
    """Step 2: a free-form request like "can you book me the calculus on december?".

    Needs a reserve/cancel verb. Class names are found by looking for the names from the database.
    """
    lowered = text.lower()
    command = next((ACTION_WORDS[w] for w in re.findall(r"[a-z]+", lowered) if w in ACTION_WORDS), None)
    if command is None:
        return None
    names = []
    for c in retrieve_all_classes(eng):
        pattern = r"\b" + "[ _]".join(map(re.escape, c.name.lower().split())) + r"\b"
        if re.search(pattern, lowered):
            names.append(c.name)
    return command, names


# =======================================================================
#                                  ANSWERING
# =======================================================================


def show_classes(eng: Engine, user: User) -> str:
    classes = retrieve_user_classes(eng, user.nick)
    if not classes:
        return "You have no classes assigned."
    lines = ["Your classes:"]
    for c in classes:
        status = "BOOKED" if c.booked else "not booked"
        lines.append(f"  {c.name} - {c.term:%d.%m.%Y %H:%M}, room {c.room} - {status}")
    return "\n".join(lines)


def handle_message(eng: Engine, user: User, text: str) -> str:
    parsed = parse(text) or find_action(eng, text)

    if parsed is None:
        # Step 3: the LLM only decides what the student wants; the answer comes from the database.
        from services.llm import classify

        label = classify(eng, text)
        return {"LIST": show_classes(eng, user), "HELP": HELP_TEXT}.get(label, REFUSAL)

    command, items = parsed
    if command == "classes_question":
        return show_classes(eng, user)
    if command == "greeting":
        return f"Hello, {user.nick}! " + HELP_TEXT
    if command == "help_question":
        return HELP_TEXT

    # reserve_command / cancel_command
    if not items:
        return "Which class? For example: 'Reserve physics'."
    run, replies = (book_class, BOOK_REPLIES) if command == "reserve_command" else (unbook_class, CANCEL_REPLIES)
    return "\n".join(f"{name}: {replies[run(eng, user.nick, name)]}" for name in items)


def run_chat(eng: Engine, user: User) -> None:
    print(f"\nHello, {user.nick}! " + HELP_TEXT)
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if text.lower() == "end":
            break
        if text:
            print(handle_message(eng, user, text))