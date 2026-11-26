# =======================================================================
#                                  IMPORTS
# =======================================================================
from services.admin import admin_menu
from services.chatbot import run_chat
from core.database import get_user, populate_db, prepare_db

# =======================================================================
#                                  MAIN
# =======================================================================


def main() -> None:
    eng = prepare_db()
    populate_db(eng)  # only fills an empty database

    print("===== WUT - RETAKE EXAM BOOKING =====")
    print("(demo users: anna, piotr, kasia, admin)")
    try:
        for _ in range(3):
            user = get_user(eng, input("Enter your nick: "))
            if user is not None:
                break
            print("Unknown nick, try again.")
        else:
            print("Too many failed attempts. Bye.")
            return

        print(f"Logged in as {user.nick}.")
        if user.role == "admin":
            admin_menu(eng, user)
        else:
            run_chat(eng, user)
    except (EOFError, KeyboardInterrupt):
        print()


if __name__ == "__main__":
    main()