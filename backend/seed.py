
import json
from pathlib import Path

from backend.database import SessionLocal, init_db
from backend.models import Restaurant, Dish

DATA_DIR = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "twiggy_genie_v1"
)


def load_json(filename):
    path = DATA_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def seed_database():
    init_db()
    db = SessionLocal()

    try:
        restaurants = load_json("restaurants.json")
        dishes = load_json("dishes.json")

        for item in restaurants:
            db.merge(Restaurant(**item))

        for item in dishes:
            db.merge(Dish(**item))

        db.commit()

        print("Database seeded successfully!")
        print(f"Restaurants imported: {len(restaurants)}")
        print(f"Dishes imported: {len(dishes)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
