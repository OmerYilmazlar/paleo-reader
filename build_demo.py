"""Refresh the GitHub Pages snapshot using the same converter as the live UI."""
import shutil
from pathlib import Path

from flask import render_template

from app import app


def main():
    root = Path(__file__).resolve().parent
    output = root / "docs"
    response = app.test_client().get("/api/studies/10445?view=workspace")
    entries = response.get_json().get("entries", [])
    expected = {"SB10", "SB26", "SB27", "SB43", "SB44", "SB49"}
    if (response.status_code != 200 or len(entries) != 6
            or {entry["name"] for entry in entries} != expected
            or any(entry["status"] != "ok" for entry in entries)):
        raise RuntimeError("Incomplete NOAA response. Keeping the previous demo.")
    with app.app_context():
        page = render_template("index.html", demo=True)
    output.mkdir(exist_ok=True)
    (output / "index.html").write_text(page, encoding="utf-8")
    (output / "sanbao.json").write_bytes(response.data)
    (output / ".nojekyll").touch()
    shutil.copytree(root / "static", output / "static", dirs_exist_ok=True)


if __name__ == "__main__":
    main()
