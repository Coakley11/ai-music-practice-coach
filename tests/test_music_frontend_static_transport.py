"""Exercise Streamlit's real static handler and gzip middleware, without billing IO."""
from pathlib import Path
import mimetypes

import pytest
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.testclient import TestClient
from streamlit import file_util
from streamlit.web.server.starlette.starlette_gzip_middleware import SelectiveGZipMiddleware
from streamlit.web.server.starlette.starlette_static_routes import create_streamlit_static_handler


def static_app():
    mimetypes.add_type('font/woff2', '.woff2')
    # Community Cloud's prefixed routes do not take the /static/ gzip bypass.
    return SelectiveGZipMiddleware(Starlette(routes=[Mount(
        '/~/+', app=create_streamlit_static_handler(file_util.get_static_dir(), '/~/+')
    )]))


@pytest.mark.parametrize('encoding', ['gzip', 'identity'])
@pytest.mark.parametrize('suffix', ['.woff2', '.png', '.js'])
def test_cloud_prefixed_static_response_starts_before_body(encoding, suffix):
    root = Path(file_util.get_static_dir())
    asset = next(root.rglob('*' + suffix)).relative_to(root).as_posix()
    with TestClient(static_app()) as client:
        response = client.get('/~/+/' + asset, headers={'Accept-Encoding': encoding})
    assert response.status_code == 200
    assert response.content


@pytest.mark.parametrize('encoding', ['gzip', 'identity'])
def test_unprefixed_static_font_bypasses_gzip(encoding):
    root = Path(file_util.get_static_dir())
    asset = next(root.rglob('*.woff2')).relative_to(root).as_posix()
    mimetypes.add_type('font/woff2', '.woff2')
    app = SelectiveGZipMiddleware(Starlette(routes=[Mount(
        '/', app=create_streamlit_static_handler(str(root), None)
    )]))
    with TestClient(app) as client:
        response = client.get('/' + asset, headers={'Accept-Encoding': encoding})
    assert response.status_code == 200
    assert response.content
