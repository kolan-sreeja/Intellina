"""Create tables and the demo account:  python seed.py"""
from database import SessionLocal, init_db
from models import User
from auth import hash_password


def seed_demo():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == "student@demo.com").first():
            db.add(User(email="student@demo.com", name="Demo Student",
                        hashed_password=hash_password("demo123")))
            db.commit()
            print("Created demo user student@demo.com")
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
    seed_demo()
