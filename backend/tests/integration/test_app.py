from collections.abc import Generator
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter

from pdf_tools.api.app import create_app
from pdf_tools.config.settings import Settings

CREDENTIALS = {"username": "test", "password": "secret"}


@pytest.fixture
def client(tmp_path: Path) -> Generator[TestClient]:
    settings = Settings.model_validate(
        {
            "app_username": CREDENTIALS["username"],
            "app_password": CREDENTIALS["password"],
            "session_secret": "key",
            "cookie_secure": "auto",
            "trust_proxy_headers": True,
            "upload_cache_ttl_secs": 1200,
        }
    )

    with TestClient(create_app(settings, tmp_path), follow_redirects=False) as client:
        yield client

    assert not list(tmp_path.glob("upload-*"))


@pytest.fixture
def logged_in(client: TestClient) -> TestClient:
    response = client.post("/login", data=CREDENTIALS)
    assert response.headers["location"] == "/"
    return client


def pdf(*widths: int) -> bytes:
    # Distinct page widths make reordering and duplicates visible in the merged PDF.
    writer = PdfWriter()
    for width in widths:
        writer.add_blank_page(width=width, height=360)

    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def upload(client: TestClient, data: bytes, count: int) -> str:
    response = client.post("/api/npages", files={"file": ("a.pdf", data, "Application/PDF")})
    assert response.status_code == 200, response.text
    assert response.json()["pages"] == count
    return response.json()["upload_id"]


def test_session_and_assets(client: TestClient) -> None:
    for method, path in [("GET", "page/a/1"), ("POST", "npages"), ("DELETE", "upload/a"), ("POST", "merge")]:
        assert client.request(method, "/api/" + path).status_code == 401

    anonymous = client.get("/")
    assert 'data-authed="0"' in anonymous.text
    assert "{{" not in anonymous.text

    script = client.get("/static/app.js")
    assert "immutable" in script.headers["cache-control"]
    assert client.get("/static/app.js", headers={"If-None-Match": script.headers["etag"]}).status_code == 304

    failed = client.post("/login", data={"username": "test", "password": "wrong"})
    assert 'data-login-error="1"' in client.get(failed.headers["location"]).text

    assert client.post("/login", data=CREDENTIALS).status_code == 303
    assert 'data-authed="1"' in client.get("/").text

    assert client.post("/logout").status_code == 303
    assert client.get("/api/page/a/1").status_code == 401


def test_login_throttle_and_proxy(client: TestClient) -> None:
    # Changing the forwarded prefix must not bypass the limit on the rightmost address.
    for i in range(6):
        response = client.post("/login", data=CREDENTIALS, headers={"X-Forwarded-For": f"10.0.0.{i}, 192.0.2.1"})
        assert response.status_code == (303 if i < 5 else 429)

    assert client.get("/healthz").text == "ok"

    other = client.post(
        "/login", data=CREDENTIALS, headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "192.0.2.2"}
    )
    assert "Secure" in other.headers["set-cookie"]

    direct = client.post("https://testserver/login", data=CREDENTIALS)
    assert "Secure" in direct.headers["set-cookie"]


def test_upload_preview_merge_delete(logged_in: TestClient, tmp_path: Path) -> None:
    client = logged_in
    first = upload(client, pdf(*range(101, 126)), 25)
    data = pdf(205)
    second = upload(client, data, 1)

    # Page 24 falls in the final, partial thumbnail batch.
    for kind in ("thumb", "full"):
        image = client.get(f"/api/page/{first}/24?kind={kind}")
        assert image.content.startswith(b"\xff\xd8")

    assert client.get(f"/api/page/{first}/26").status_code == 400

    # A lossless merge of one whole PDF must preserve the original bytes.
    single = [{"upload": second, "page": 1}]
    assert client.post("/api/merge", json={"layout": single, "quality": 100}).content == data

    layout = [{"upload": first, "page": 24}, *single, {"upload": first, "page": 3}, {"upload": first, "page": 3}]
    for quality in (100, 50):
        response = client.post("/api/merge", json={"layout": layout, "quality": quality})
        assert response.headers["content-type"] == "application/pdf"
        assert [p.mediabox.width for p in PdfReader(BytesIO(response.content)).pages] == [124, 205, 103, 103]
        assert not list(tmp_path.glob("merge-*"))

    assert client.delete(f"/api/upload/{second}").status_code == 204
    missing = client.post("/api/merge", json={"layout": layout})
    assert missing.status_code == 404
    assert missing.headers["missing-upload"] == second
    assert client.get(f"/api/page/{second}/1").status_code == 404


def test_invalid_requests(logged_in: TestClient, tmp_path: Path) -> None:
    client = logged_in
    for data in (b"bad", b"%PDF-broken"):
        assert client.post("/api/npages", files={"file": ("a.pdf", data, "application/pdf")}).status_code == 400

    assert not list(tmp_path.glob("upload-*"))

    assert client.post("/api/merge", content=b"not JSON").status_code == 415
    assert client.post("/api/merge", json={"layout": ["x" * (1 << 20)]}).status_code == 413

    ref = {"upload": "missing", "page": 1}
    for body in (
        {"layout": []},
        {"layout": [ref] * 5001},
        {"layout": [ref], "quality": 9},
        {"layout": [ref], "quality": 101},
    ):
        assert client.post("/api/merge", json=body).status_code == 400


def test_quality_controls_image_size(logged_in: TestClient) -> None:
    # A noisy image makes the effect of compression visible in the file size.
    buf = BytesIO()
    Image.effect_noise((800, 800), 64).save(buf, "PDF", resolution=400, quality=95)

    key = upload(logged_in, buf.getvalue(), 1)
    layout = [{"upload": key, "page": 1}]

    def size(quality: int) -> int:
        result = logged_in.post("/api/merge", json={"layout": layout, "quality": quality})
        assert result.status_code == 200
        return len(result.content)

    assert 2 * size(10) < size(90)


@pytest.mark.parametrize("quality", [100, 80])
def test_join_whole_documents(logged_in: TestClient, quality: int) -> None:
    a = upload(logged_in, pdf(201, 202), 2)
    b = upload(logged_in, pdf(101), 1)
    layout = [{"upload": b, "page": 1}, {"upload": a, "page": 1}, {"upload": a, "page": 2}]

    result = logged_in.post("/api/merge", json={"quality": quality, "layout": layout})
    assert [page.mediabox.width for page in PdfReader(BytesIO(result.content)).pages] == [101, 201, 202]
