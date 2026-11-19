# =======================================================================
#                                  IMPORTS
# =======================================================================
from pathlib import Path

from lark import Lark
from lark.exceptions import LarkError
from sqlalchemy.engine.base import Engine

from database import User, book_class, retrieve_user_classes, unbook_class

# =======================================================================
#                                  CONFIG
# =======================================================================

PARSER = Lark(Path(__file__).with_name("grammar.txt").read_text(encoding="utf-8"), start="start")

HELP_TEXT = """You can ask me:
  - "What are my classes?"   (your classes and their status)
  - "Reserve physics"        (book a class)
  - "Cancel physics"         (cancel a reservation)
Type 'end' to quit."""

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

# =======================================================================
#                                  LOGIC
# =======================================================================


def parse(text: str) -> tuple[str, str | None] | None:
    """Parses a message with the grammar. Returns (command, class name) or None."""
    try:
        tree = PARSER.parse(" ".join(text.lower().split()))
    except LarkError:
        return None
    command = tree.children[0]
    item = next(command.scan_values(lambda token: token.type == "ITEM"), None)
    return str(command.data), (str(item) if item else None)


def handle_message(eng: Engine, user: User, text: str) -> str:
    parsed = parse(text)

    if parsed is None:  # the grammar does not understand -> LLM
        from llm import answer

        return answer(eng, user, text)

    command, item = parsed
    if command == "classes_question":
        classes = retrieve_user_classes(eng, user.nick)
        if not classes:
            return "You have no classes assigned."
        lines = ["Your classes:"]
        for c in classes:
            status = "BOOKED" if c.booked else "not booked"
            lines.append(f"  {c.name} - {c.term:%d.%m.%Y %H:%M}, room {c.room} - {status}")
        return "\n".join(lines)
    if command == "reserve_command":
        return BOOK_REPLIES[book_class(eng, user.nick, item)]
    if command == "cancel_command":
        return CANCEL_REPLIES[unbook_class(eng, user.nick, item)]
    if command == "greeting":
        return f"Hello, {user.nick}! " + HELP_TEXT
    return HELP_TEXT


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