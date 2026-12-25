"""Public challenge entry point: original API, bearer-authenticated MCP and
same-origin browser UI. The intentionally public demo-token endpoint creates
isolated synthetic users. No real transactions or production data.
"""
from pathlib import Path

from starlette.staticfiles import StaticFiles

from app.core.config import settings
from app.genie.settings import get_genie_settings
from app.core.public_demo import PublicDemoGuard
from app.main import app as application
from starlette.responses import RedirectResponse


def create_hosted_app(frontend: Path):
    if settings.APP_ENV.casefold() != "production":
        raise RuntimeError("Hosted entry point requires APP_ENV=production.")
    if not settings.ENABLE_TEST_TOKEN_ENDPOINT:
        raise RuntimeError("Public challenge requires ENABLE_TEST_TOKEN_ENDPOINT=true.")
    if settings.JWT_SECRET_KEY.lower().startswith(("replace_", "change_me", "your-", "example")):
        raise RuntimeError("Configure a random private JWT secret.")
    if not get_genie_settings().GEMINI_API_KEY.get_secret_value().strip():
        raise RuntimeError("Configure GEMINI_API_KEY in the hosting environment.")
    if not (frontend / "index.html").is_file() or not (frontend / "assets").is_dir():
        raise RuntimeError("Client build missing. Build client/ before starting.")
    # Keep GET / as the original API status endpoint. Reviewers open /app/.
    # Vite built assets and existing image URLs use the same origin.
    application.mount("/assets", StaticFiles(directory=frontend / "assets"), name="client-assets")
    application.mount("/app", StaticFiles(directory=frontend, html=True), name="client")
    guarded_app = PublicDemoGuard(application)

    async def hosted_app(scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["path"] == "/"
            and scope["method"] in {"GET", "HEAD"}
        ):
            return await RedirectResponse(
                url="/app/",
                status_code=307,
            )(scope, receive, send)

        return await guarded_app(scope, receive, send)

    return hosted_app


app = create_hosted_app(Path(__file__).resolve().parents[2] / "client" / "dist")
