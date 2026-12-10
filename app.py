"""Local web application and public read-only HTTP API."""
import os
import simplejson as json
from flask import Flask, Response, render_template, request

from paleo import Problem, STUDY_LIMIT, catalog, convert, study_id

app = Flask(__name__)


def encoded(value):
    return json.dumps(value, use_decimal=True, ensure_ascii=False, allow_nan=False, indent=2)


def reply(value, status=200):
    return Response(encoded(value), status=status, mimetype="application/json")


@app.errorhandler(Problem)
def problem(exc):
    return reply({"error": str(exc)}, exc.status)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/studies")
@app.get("/api/studies/<identifier>")
@app.get("/api/studies/<identifier>/datasets/<key>")
def studies(identifier=None, key=None):
    identifier = study_id(identifier or request.args.get("study", ""))
    info, files = catalog(identifier)
    budget = [STUDY_LIMIT]
    if key:
        item = next((item for item in files if item["id"] == key), None)
        if not item:
            raise Problem("Dataset number does not exist in this study.", 404)
        dataset = convert(item, budget)
        return reply(dataset, dataset.get("httpStatus", 200))
    if request.args.get("view") == "catalog":
        return reply(dict(study=info, datasets=[{k:v for k,v in f.items() if k != "variables"} for f in files]))
    if request.args.get("view") == "workspace":
        entries = []
        for item in files:
            data = convert(item, budget)
            columns = data.get("columns", [])
            # Ship display cells as strings to preserve Decimal precision in browsers.
            cells = [["" if row[col] is None else str(row[col]) for col in columns]
                     for row in data.get("rows", [])]
            entries.append(dict(name=data["name"], source=data["source"], status=data["status"],
                                columns=columns, cells=cells,
                                rowCount=data.get("rowCount", 0), error=data.get("error"), text=encoded(data)))
        return reply(dict(study=encoded(info), entries=entries))
    return reply(dict(study=info, datasets=[convert(item, budget) for item in files]))


if __name__ == "__main__":
    from waitress import serve
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8765"))
    print(f"Starting Paleo Reader at http://{host}:{port}", flush=True)
    serve(app, host=host, port=port)
