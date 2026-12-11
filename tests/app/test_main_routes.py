from fastapi.testclient import TestClient

from app.main import app


def test_root_redirects_to_ui_v2():
    with TestClient(app) as client:
        response = client.get("/", follow_redirects=False)
        page = client.get(response.headers["location"])
        icon = client.get("/Icon-LS2N.ico")

    assert response.status_code == 307
    assert response.headers["location"] == "/index.html"
    assert page.status_code == 200
    assert '<link rel="stylesheet" href="css/index.css">' in page.text
    assert '<link rel="icon" href="/Icon-LS2N.ico"' in page.text
    assert icon.status_code == 200
    assert icon.content
