from flask import Flask, jsonify

from .auth import require_admin
from .store import user_store

app = Flask(__name__)


@app.get("/admin/stats")
@require_admin
def stats():
    return jsonify(users=42)


@app.delete("/users/<int:user_id>")
def delete_user(user_id):
    user_store.delete(user_id)
    return jsonify(deleted=True)
