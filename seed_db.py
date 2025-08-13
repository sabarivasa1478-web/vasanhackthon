from pymongo import MongoClient
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/festival_planner")
client = MongoClient(MONGO_URI)
db = client.get_default_database()
events = db.events

sample = [
    {"title": "Summer Music Fest", "date": datetime(2025, 8, 23, 18, 0), "location": "City Park Amphitheatre", "description": "Bands, food trucks, and fireworks."},
    {"title": "Lantern Night", "date": datetime(2025, 9, 6, 19, 30), "location": "Riverfront", "description": "Lanterns and live acoustic sets."},
    {"title": "Harvest Food Fair", "date": datetime(2025, 10, 10, 10, 0), "location": "Market Square", "description": "Local vendors, cooking demos."},
    {"title": "Indie Film Weekend", "date": datetime(2025, 11, 1, 14, 0), "location": "Old Town Theater", "description": "Short films and Q&A with directors."}
]

events.delete_many({})  # clear (demo)
events.insert_many(sample)
print("Seeded sample events.")