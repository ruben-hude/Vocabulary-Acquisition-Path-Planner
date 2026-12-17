from fastapi.testclient import TestClient

from app.main import app


def test_root_redirects_to_ui_v2():
    with TestClient(app) as client:
        response = client.get("/", follow_redirects=False)
        page = client.get(response.headers["location"])
        icon = client.get("/images/Icon-LS2N.ico")

    assert response.status_code == 307
    assert response.headers["location"] == "/index.html"
    assert page.status_code == 200
    assert '<link rel="stylesheet" href="css/index.css">' in page.text
    assert '<link rel="icon" href="/images/Icon-LS2N.ico"' in page.text
    assert icon.status_code == 200
    assert icon.content


def test_legacy_pages_and_routes_are_removed():
    with TestClient(app) as client:
        jaccard_page = client.get("/document-graph.html")
        old_path_page = client.get("/render.html")
        old_path_api = client.get("/api/path/98")
        old_similarities_api = client.get("/api/similarities")
        old_similarity_api = client.get("/api/similarity/11/98")
        jaccard_api = client.get("/api/document-graph")
        jaccard_path_api = client.get("/api/document-path/11/98")
        learner_similarity_api = client.get("/api/similarities/you")
        directional_page = client.get("/coverage-graph.html")
        profile_page = client.get("/index.html")

    assert jaccard_page.status_code == 404
    assert old_path_page.status_code == 404
    assert old_path_api.status_code == 404
    assert old_similarities_api.status_code == 404
    assert old_similarity_api.status_code == 404
    assert jaccard_api.status_code == 404
    assert jaccard_path_api.status_code == 404
    assert learner_similarity_api.status_code == 200
    assert learner_similarity_api.json() == {"links": []}
    assert directional_page.status_code == 200
    assert profile_page.status_code == 200
    assert 'id="parcours"' not in profile_page.text
    assert 'id="current-path-link"' in profile_page.text
    assert "Trouver un chemin dans le graphe" in profile_page.text
    assert ">Graphe des livres<" in profile_page.text
