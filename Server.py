"""Flask backend for the AI HR Interview app.
Run:  pip install -r requirements.txt && python server.py  ->  http://localhost:5000
The API key is typed in the page and only forwarded to Anthropic; it is never stored.
"""
from flask import Flask, jsonify, request, send_from_directory

import evaluator
from questions import DEFAULT_QUESTIONS

app = Flask(__name__, static_folder="static", static_url_path="")


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/questions")
def questions():
    return jsonify(DEFAULT_QUESTIONS)


@app.route("/api/turn", methods=["POST"])
def turn():
    d = request.get_json(silent=True) or {}
    if not (d.get("api_key") and d.get("question") and d.get("answer")):
        return jsonify({"error": "Missing api_key, question or answer."}), 400
    try:
        return jsonify(evaluator.turn(
            d["api_key"].strip(), d.get("role", ""), d.get("name", "there"),
            d["question"], d["answer"], bool(d.get("followup_allowed", True))))
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 500


@app.route("/api/report", methods=["POST"])
def report():
    d = request.get_json(silent=True) or {}
    if not (d.get("api_key") and d.get("items")):
        return jsonify({"error": "Missing api_key or items."}), 400
    try:
        return jsonify({"summary": evaluator.report(d["api_key"].strip(), d.get("role", ""), d["items"])})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)