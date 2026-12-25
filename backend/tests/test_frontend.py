"""Frontend integration checks: the React code and the API must agree. (No browser needed.)"""
import re

import pytest

from app.config import PROJECT_ROOT
from app.services.investigation_service import REVIEWER_ROLES

SRC = PROJECT_ROOT / "frontend" / "src"
FILES = {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8") for p in SRC.rglob("*.js*")}
# Values filled in at run time, such as `/api/beds/${id}`, become {x}.
CALLS = sorted({m.split("?")[0] for text in FILES.values() for m in re.findall(r"""['"`](/api/[^'"`]+)""", re.sub(r"\$\{[^}]+\}", "{x}", text).replace("{x}/api", "/api"))})


def test_the_landing_page_and_the_six_requested_pages():
    routes = set(re.findall(r'<Route path="([^"*]+)"', FILES["App.jsx"]))
    assert routes == {"login", "agents", "overview", "bed-flow", "staffing", "policies", "inbox", "reports", "investigation"}      # /investigation only redirects
    assert "<Route index element={<Start />}" in FILES["App.jsx"]


@pytest.mark.parametrize("path", CALLS)
def test_every_address_used_by_react_exists_in_the_api(client, path):
    parts = path.split("/")
    known = [p.split("/") for p in client.get("/openapi.json").json()["paths"]]
    assert any(len(k) == len(parts) and all(a == b or "{" in a or "{" in b for a, b in zip(k, parts)) for k in known), path


def test_no_secrets_or_unfinished_code_in_react():
    text = "\n".join(FILES.values())
    assert len(CALLS) >= 15
    assert not re.search(r"AIza[\w-]{20,}|GEMINI_API_KEY\s*=|VITE_\w*KEY|TODO|FIXME|lorem ipsum", text, re.I)


def test_env_file_is_ignored_by_git():
    assert ".env" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").split()


def test_sign_in_roles_match_the_roles_the_backend_accepts():
    roles = re.findall(r"role: '([^']+)'.*?canDecide: (true|false), home: '([^']+)', pages: \[([^\]]+)\]", FILES["services/roles.js"])
    assert len(roles) == 3
    assert {name for name, can, _, _ in roles if can == "true"} == REVIEWER_ROLES
    assert all(home in pages for _, _, home, pages in roles)      # every role can open its own dashboard
