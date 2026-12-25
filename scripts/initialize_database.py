"""Create the SQLite tables. Existing data is kept unless you pass --reset.

    python scripts/initialize_database.py
    python scripts/initialize_database.py --reset     # deletes ALL data, including investigation history
"""
import argparse

import _path  # noqa: F401
from app.models import Base
from app.services.database import engine, init_db

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reset", action="store_true", help="drop every table first (removes investigation history)")
    if p.parse_args().reset:
        Base.metadata.drop_all(engine)
        print("Dropped all tables.")
    init_db()
    print(f"{len(Base.metadata.tables)} tables ready in {engine.url.database}")
