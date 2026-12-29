from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StringConstraints

from app import config, db
from app.core.llm_explainer import make_explainer
from app.core.pipeline import check_text
from app.models import EvidenceCard

PAGE = Path(__file__).parent / "static" / "index.html"


class CheckRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


def create_app(db_path: Path | None = None, explainer=None) -> FastAPI:
    app = FastAPI(title="PehleCheck")

    def connect():
        return db.connect(db_path or config.db_path())

    @app.exception_handler(RequestValidationError)
    def invalid(request: Request, error: RequestValidationError):
        # The default body repeats the input; a pitch must never be echoed.
        return JSONResponse(status_code=422, content={"detail": [
            {"type": e["type"], "msg": e["msg"]} for e in error.errors()]})

    @app.post("/check")
    def check(request: CheckRequest) -> EvidenceCard:
        conn = connect()
        try:
            return check_text(conn, request.text, explainer=explainer)
        finally:
            conn.close()

    @app.get("/health")
    def health():
        conn = connect()
        try:
            lists = db.list_status(conn)
        finally:
            conn.close()
        return {"status": "ok" if all(s.loaded for s in lists) else "degraded", "lists": lists}

    @app.get("/")
    def page():
        return FileResponse(PAGE, media_type="text/html; charset=utf-8")

    return app


app = create_app(explainer=make_explainer())
