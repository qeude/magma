"""Puts web/style.css and web/icon.svg in the program: src/look.blood."""
import json, pathlib
r = pathlib.Path(__file__).resolve().parent.parent
text = lambda f: json.dumps((r / "web" / f).read_text(), ensure_ascii=False).replace("$", "$$")
(r / "src/look.blood").write_text(f'// Made by runner/look.py from web/.\nnamespace magma\n\npub const STYLE: str = {text("style.css")}\npub const ICON: str = {text("icon.svg")}\n')
