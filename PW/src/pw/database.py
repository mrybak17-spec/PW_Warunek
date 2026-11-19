# =====================================================================================
#                                    INCLUDES
# =====================================================================================
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    create_engine,
    func,
    select,
)
from sqlalchemy.engine.base import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

# =====================================================================================
#                                     DATA MODEL
# =====================================================================================
ROLES = ("user", "admin")
CLASS_LENGTH = timedelta(minutes=90)  # two things closer than this overlap


@dataclass
class User:
    nick: str
    role: str = "user"


@dataclass
class ClassInfo:
    name: str
    term: datetime
    room: str
    booked: bool = False  # only meaningful for a student's own classes


example_users: list[User] = [
    User("admin", "admin"),
    User("anna"),
    User("piotr"),
    User("kasia"),
]

example_classes: list[ClassInfo] = [
    ClassInfo("Calculus", datetime(2026, 12, 10, 10, 0), "GG101"),
    ClassInfo("Physics", datetime(2026, 12, 10, 10, 30), "Lab5"),  # overlaps Calculus
    ClassInfo("Programming", datetime(2026, 12, 14, 14, 0), "MiNI316"),
    ClassInfo("Algebra", datetime(2026, 12, 15, 11, 30), "GG205"),
    ClassInfo("Electronics", datetime(2026, 12, 16, 8, 0), "EE12"),
]

# nick -> classes assigned to that student
example_assignments: dict[str, list[str]] = {
    "anna": ["Calculus", "Physics", "Programming"],
    "piotr": ["Algebra", "Electronics", "Calculus"],
    "kasia": ["Programming", "Physics", "Electronics"],
}


# =====================================================================================
#                                  DATABASE INTERFACE
# =====================================================================================
class DatabaseModel(DeclarativeBase):
    pass


class UserModel(DatabaseModel):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    nick: Mapped[str] = mapped_column(String(100), unique=True)
    role: Mapped[str] = mapped_column(String(20))

    def from_model(self) -> User:
        return User(nick=self.nick, role=self.role)


class ClassModel(DatabaseModel):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    term: Mapped[datetime] = mapped_column(DateTime())
    room: Mapped[str] = mapped_column(String(50))


class UserClassModel(DatabaseModel):
    """A class given to a student. 'booked' is False until the student reserves it."""

    __tablename__ = "user_classes"
    __table_args__ = (UniqueConstraint("user_id", "class_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    booked: Mapped[bool] = mapped_column(Boolean(), default=False)


def _key(text: str) -> str:
    """'Linear Algebra' and 'linear_algebra' are the same class name."""
    return text.strip().lower().replace(" ", "_")


def _find_user(session: Session, nick: str) -> UserModel | None:
    return session.scalars(
        select(UserModel).where(func.lower(UserModel.nick) == nick.strip().lower())
    ).first()


def _find_class(session: Session, name: str) -> ClassModel | None:
    return session.scalars(
        select(ClassModel).where(func.replace(func.lower(ClassModel.name), " ", "_") == _key(name))
    ).first()


def _overlap(a: datetime, b: datetime) -> bool:
    return abs(a - b) < CLASS_LENGTH


# =====================================================================================
#                                      SETUP
# =====================================================================================
def prepare_db() -> Engine:
    Path("local").mkdir(parents=True, exist_ok=True)

    engine = create_engine("sqlite:///local/classes.db")
    DatabaseModel.metadata.create_all(engine)

    return engine


def populate_db(eng: Engine) -> None:
    """Fills an empty database with sample data."""
    if retrieve_all_users(eng):
        return
    for user in example_users:
        add_user(eng, user.nick, user.role)
    for c in example_classes:
        add_class(eng, c.name, c.term, c.room)
    for nick, names in example_assignments.items():
        for name in names:
            give_class(eng, nick, name)


def clear_db(eng: Engine) -> None:
    with Session(eng) as session:
        for model in (UserClassModel, ClassModel, UserModel):
            session.query(model).delete()
        session.commit()


# =====================================================================================
#                                       USERS
# =====================================================================================
def get_user(eng: Engine, nick: str) -> User | None:
    with Session(eng) as session:
        user = _find_user(session, nick)
        return user.from_model() if user else None


def retrieve_all_users(eng: Engine) -> list[User]:
    with Session(eng) as session:
        return [u.from_model() for u in session.scalars(select(UserModel).order_by(UserModel.id))]


def add_user(eng: Engine, nick: str, role: str = "user") -> bool:
    """Adds a user. No empty nicks, no unknown roles, no duplicates."""
    if not nick.strip() or role not in ROLES:
        return False
    with Session(eng) as session:
        if _find_user(session, nick) is not None:
            return False
        session.add(UserModel(nick=nick.strip(), role=role))
        session.commit()
        return True


def delete_user(eng: Engine, nick: str) -> bool:
    with Session(eng) as session:
        user = _find_user(session, nick)
        if user is None:
            return False
        session.query(UserClassModel).filter(UserClassModel.user_id == user.id).delete()
        session.delete(user)
        session.commit()
        return True


# =====================================================================================
#                                       CLASSES
# =====================================================================================
def retrieve_all_classes(eng: Engine) -> list[ClassInfo]:
    with Session(eng) as session:
        rows = session.scalars(select(ClassModel).order_by(ClassModel.term)).all()
        return [ClassInfo(c.name, c.term, c.room) for c in rows]


def add_class(eng: Engine, name: str, term: datetime, room: str) -> str:
    """Returns: ok / empty / duplicate / room_busy."""
    if not name.strip() or not room.strip():
        return "empty"
    with Session(eng) as session:
        if _find_class(session, name) is not None:
            return "duplicate"
        # Two classes cannot use the same room at the same time.
        in_room = session.scalars(
            select(ClassModel.term).where(func.lower(ClassModel.room) == room.strip().lower())
        ).all()
        if any(_overlap(term, other) for other in in_room):
            return "room_busy"
        session.add(ClassModel(name=name.strip(), term=term, room=room.strip()))
        session.commit()
        return "ok"


def delete_class(eng: Engine, name: str) -> bool:
    with Session(eng) as session:
        cls = _find_class(session, name)
        if cls is None:
            return False
        session.query(UserClassModel).filter(UserClassModel.class_id == cls.id).delete()
        session.delete(cls)
        session.commit()
        return True


# =====================================================================================
#                              GIVING CLASSES TO STUDENTS
# =====================================================================================
def give_class(eng: Engine, nick: str, name: str) -> str:
    """Returns: ok / no_user / no_class / already."""
    with Session(eng) as session:
        user, cls = _find_user(session, nick), _find_class(session, name)
        if user is None:
            return "no_user"
        if cls is None:
            return "no_class"
        link = session.scalars(
            select(UserClassModel).where(
                UserClassModel.user_id == user.id, UserClassModel.class_id == cls.id
            )
        ).first()
        if link is not None:
            return "already"
        session.add(UserClassModel(user_id=user.id, class_id=cls.id, booked=False))
        session.commit()
        return "ok"


def take_class(eng: Engine, nick: str, name: str) -> bool:
    """Takes a class away from a student (also drops his reservation)."""
    with Session(eng) as session:
        user, cls = _find_user(session, nick), _find_class(session, name)
        if user is None or cls is None:
            return False
        deleted = (
            session.query(UserClassModel)
            .filter(UserClassModel.user_id == user.id, UserClassModel.class_id == cls.id)
            .delete()
        )
        session.commit()
        return deleted > 0


def retrieve_user_classes(eng: Engine, nick: str) -> list[ClassInfo]:
    """The student's classes with their status (booked or not)."""
    with Session(eng) as session:
        user = _find_user(session, nick)
        if user is None:
            return []
        rows = session.execute(
            select(ClassModel, UserClassModel.booked)
            .join(UserClassModel, UserClassModel.class_id == ClassModel.id)
            .where(UserClassModel.user_id == user.id)
            .order_by(ClassModel.term)
        ).all()
        return [ClassInfo(c.name, c.term, c.room, booked) for c, booked in rows]


# =====================================================================================
#                                    RESERVATIONS
# =====================================================================================
def _get_link(session: Session, nick: str, name: str) -> tuple[UserClassModel | None, ClassModel | None]:
    user, cls = _find_user(session, nick), _find_class(session, name)
    if user is None or cls is None:
        return None, None
    link = session.scalars(
        select(UserClassModel).where(
            UserClassModel.user_id == user.id, UserClassModel.class_id == cls.id
        )
    ).first()
    return link, cls


def book_class(eng: Engine, nick: str, name: str) -> str:
    """Returns: ok / unknown / not_assigned / already / overlap."""
    with Session(eng) as session:
        if _find_class(session, name) is None or _find_user(session, nick) is None:
            return "unknown"
        link, cls = _get_link(session, nick, name)
        if link is None or cls is None:
            return "not_assigned"
        if link.booked:
            return "already"
        # A student cannot be at two classes at once.
        booked_terms = session.scalars(
            select(ClassModel.term)
            .join(UserClassModel, UserClassModel.class_id == ClassModel.id)
            .where(UserClassModel.user_id == link.user_id, UserClassModel.booked.is_(True))
        ).all()
        if any(_overlap(cls.term, other) for other in booked_terms):
            return "overlap"
        link.booked = True
        session.commit()
        return "ok"


def unbook_class(eng: Engine, nick: str, name: str) -> str:
    """Returns: ok / unknown / not_assigned / not_booked."""
    with Session(eng) as session:
        if _find_class(session, name) is None or _find_user(session, nick) is None:
            return "unknown"
        link, _ = _get_link(session, nick, name)
        if link is None:
            return "not_assigned"
        if not link.booked:
            return "not_booked"
        link.booked = False
        session.commit()
        return "ok"


if __name__ == "__main__":
    eng = prepare_db()
    populate_db(eng)
    print("Database ready.")
    for u in retrieve_all_users(eng):
        print(u, [c.name for c in retrieve_user_classes(eng, u.nick)])