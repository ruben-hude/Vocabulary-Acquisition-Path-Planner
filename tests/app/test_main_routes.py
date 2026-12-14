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


def test_jaccard_graph_page_is_removed_and_directional_page_is_available():
    with TestClient(app) as client:
        jaccard_page = client.get("/document-graph.html")
        directional_page = client.get("/coverage-graph.html")
        profile_page = client.get("/index.html")

    assert jaccard_page.status_code == 404
    assert directional_page.status_code == 200
    assert profile_page.status_code == 200
    assert 'id="parcours"' not in profile_page.text
    assert 'id="current-path-link"' in profile_page.text
    assert "Trouver un chemin dans le graphe" in profile_page.text
    assert ">Graphe des livres<" in profile_page.text
