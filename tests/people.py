"""A person in the test database. SudoClip itself has one owner; a second one shows that nobody's things get mixed up."""
import time


def person(email):
    from studio import config, db
    uid = "u_" + "".join(c for c in email.lower() if c.isalnum())[:30]
    with db.engine.begin() as c:
        c.execute(db.users.insert().values(id=uid, email=email.lower(), name=email.split("@")[0], created_at=time.time()))
        u = c.execute(db.users.select().where(db.users.c.id == uid)).first()
    config.user_dir(uid).mkdir(parents=True, exist_ok=True)
    return u
