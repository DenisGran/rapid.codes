from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.core.config import PROD

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.globals["show_docs"] = not PROD
