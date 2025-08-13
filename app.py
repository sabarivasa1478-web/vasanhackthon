import os
from datetime import datetime
from bson.objectid import ObjectId
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

# Load .env
load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://vasan143:vasan1478@cluster1.itijccg.mongodb.net/")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")

app = Flask(__name__)
app.secret_key = SECRET_KEY

client = MongoClient("mongodb+srv://vasan143:vasan1478@cluster1.itijccg.mongodb.net/")
db = client.get_default_database("vasandb")  # uses DB from URI or 'festival_planner'
users = db.users
events_col = db.events

# ----------------------
# Helpers
# ----------------------
def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return users.find_one({"_id": ObjectId(user_id)})

def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

# ----------------------
# Routes - pages
# ----------------------
@app.route("/")
def index():
    # show upcoming 10 events
    upcoming = list(events_col.find().sort("date", 1).limit(10))
    return render_template("index.html", events=upcoming, user=current_user())

@app.route("/events")
def events():
    # list all events, optionally filter by search
    q = request.args.get("q", "").strip()
    cursor = events_col.find()
    if q:
        cursor = cursor.find({"$text": {"$search": q}})
    all_events = list(cursor.sort("date", 1))
    return render_template("events.html", events=all_events, user=current_user(), query=q)

@app.route("/event/<event_id>")
def event_detail(event_id):
    ev = events_col.find_one({"_id": ObjectId(event_id)})
    if not ev:
        flash("Event not found.", "danger")
        return redirect(url_for("events"))
    return render_template("event_detail.html", event=ev, user=current_user())

# ----------------------
# Authentication
# ----------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        if not username or not password:
            flash("Provide username and password", "warning")
            return redirect(url_for("register"))
        if users.find_one({"username": username}):
            flash("Username already taken", "danger")
            return redirect(url_for("register"))
        password_hash = generate_password_hash(password)
        result = users.insert_one({"username": username, "password_hash": password_hash, "bookmarks": []})
        session["user_id"] = str(result.inserted_id)
        flash("Welcome! Account created.", "success")
        return redirect(url_for("index"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        u = users.find_one({"username": username})
        if not u or not check_password_hash(u["password_hash"], password):
            flash("Invalid credentials", "danger")
            return redirect(url_for("login"))
        session["user_id"] = str(u["_id"])
        flash("Logged in successfully", "success")
        next_url = request.args.get("next") or url_for("index")
        return redirect(next_url)
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out", "info")
    return redirect(url_for("index"))

# ----------------------
# Bookmark APIs
# ----------------------
@app.route("/bookmark/<event_id>", methods=["POST"])
@login_required
def bookmark_event(event_id):
    user = current_user()
    ev = events_col.find_one({"_id": ObjectId(event_id)})
    if not ev:
        return jsonify({"error": "Event not found"}), 404
    # toggle bookmark
    bookmarks = user.get("bookmarks", [])
    ev_oid = ObjectId(event_id)
    if ev_oid in bookmarks:
        users.update_one({"_id": user["_id"]}, {"$pull": {"bookmarks": ev_oid}})
        action = "removed"
    else:
        users.update_one({"_id": user["_id"]}, {"$addToSet": {"bookmarks": ev_oid}})
        action = "added"
    return jsonify({"status": "ok", "action": action})

@app.route("/bookmarks")
@login_required
def bookmarks():
    user = current_user()
    bookmark_ids = user.get("bookmarks", [])
    # ensure conversion to ObjectId list
    bookmark_ids = [ObjectId(i) for i in bookmark_ids]
    bookmarked_events = list(events_col.find({"_id": {"$in": bookmark_ids}}).sort("date", 1))
    return render_template("bookmarks.html", events=bookmarked_events, user=user)

# ----------------------
# API (JSON) - simple endpoints
# ----------------------
@app.route("/api/events")
def api_events():
    evs = list(events_col.find().sort("date", 1))
    out = []
    for e in evs:
        out.append({
            "id": str(e["_id"]),
            "title": e["title"],
            "date": e["date"].isoformat() if isinstance(e["date"], datetime) else e["date"],
            "location": e.get("location"),
            "description": e.get("description", "")
        })
    return jsonify(out)

@app.route("/api/bookmark", methods=["POST"])
def api_bookmark():
    if "user_id" not in session:
        return jsonify({"error": "not_authenticated"}), 401
    data = request.json or {}
    eid = data.get("event_id")
    if not eid:
        return jsonify({"error": "missing_event_id"}), 400
    uid = ObjectId(session["user_id"])
    eid_oid = ObjectId(eid)
    u = users.find_one({"_id": uid})
    if not u:
        return jsonify({"error": "user_not_found"}), 404
    # toggle
    if eid_oid in u.get("bookmarks", []):
        users.update_one({"_id": uid}, {"$pull": {"bookmarks": eid_oid}})
        return jsonify({"status": "removed"})
    else:
        users.update_one({"_id": uid}, {"$addToSet": {"bookmarks": eid_oid}})
        return jsonify({"status": "added"})

# ----------------------
# Admin-ish route to add events (very simple, for dev only)
# ----------------------
@app.route("/admin/add_event", methods=["GET", "POST"])
def add_event():
    # WARNING: no auth here - for demo. Protect in real apps.
    if request.method == "POST":
        title = request.form["title"].strip()
        date_str = request.form["date"].strip()
        location = request.form["location"].strip()
        description = request.form.get("description", "")
        try:
            dt = datetime.fromisoformat(date_str)
        except Exception:
            flash("Invalid date format. Use YYYY-MM-DD or full ISO format.", "danger")
            return redirect(url_for("add_event"))
        events_col.insert_one({
            "title": title,
            "date": dt,
            "location": location,
            "description": description
        })
        flash("Event added", "success")
        return redirect(url_for("events"))
    return """
    <h3>Admin add event (DEV only)</h3>
    <form method="post">
      <label>Title: <input name="title"></label><br>
      <label>Date (YYYY-MM-DD): <input name="date"></label><br>
      <label>Location: <input name="location"></label><br>
      <textarea name="description" placeholder="Description"></textarea><br>
      <button type="submit">Add</button>
    </form>
    """

# ----------------------
# Helper: ensure text index for search
# ----------------------
@app.before_request
def ensure_indexes():
    events_col.create_index([("title", "text"), ("location", "text"), ("description", "text")])

# Call it right after defining the function
ensure_indexes()


# ----------------------
# Run
# ----------------------
if __name__ == "_main_":
    app.run(debug=True)
