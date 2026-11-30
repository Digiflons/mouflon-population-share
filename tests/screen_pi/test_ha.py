import pytest
from mouflon_screen import ha

from .conftest import ENTITY, TOKEN


def client(fake, token=TOKEN):
    return ha.HomeAssistant(fake.url, token, ENTITY, timeout=5)


def test_reads_state_and_image_with_the_token_in_the_header(fake_ha):
    home = client(fake_ha)
    assert home.state() == fake_ha.state
    assert home.image() == fake_ha.image
    paths = [path for path, _ in fake_ha.requests]
    assert paths == [f"/api/states/{ENTITY}", f"/api/image_proxy/{ENTITY}"]
    assert all(auth == f"Bearer {TOKEN}" for _, auth in fake_ha.requests)
    assert all(TOKEN not in path for path, _ in fake_ha.requests)


def test_wrong_token_is_unauthorized(fake_ha):
    with pytest.raises(ha.Unauthorized) as error:
        client(fake_ha, token="x" * 40).state()
    assert "x" * 40 not in str(error.value)


def test_missing_entity(fake_ha):
    home = ha.HomeAssistant(fake_ha.url, TOKEN, "image.other", timeout=5)
    with pytest.raises(ha.Missing):
        home.state()


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
def test_unavailable_image(fake_ha, state):
    fake_ha.state = state
    with pytest.raises(ha.Unavailable):
        client(fake_ha).state()


def test_server_error_counts_as_unreachable(fake_ha):
    fake_ha.status = 500
    with pytest.raises(ha.Unreachable):
        client(fake_ha).state()


def test_nobody_listening_is_unreachable():
    home = ha.HomeAssistant("http://127.0.0.1:9", TOKEN, ENTITY, timeout=2)
    with pytest.raises(ha.Unreachable) as error:
        home.state()
    assert TOKEN not in str(error.value)


def test_redirects_are_refused_so_the_token_never_travels(fake_ha):
    fake_ha.redirect_to = "http://198.51.100.7/steal"
    with pytest.raises(ha.Unreachable, match="redirect"):
        client(fake_ha).state()
    assert len(fake_ha.requests) == 1


def test_not_an_image(fake_ha):
    fake_ha.content_type = "text/html"
    with pytest.raises(ha.BadImage):
        client(fake_ha).image()


def test_oversized_answer_is_refused(fake_ha, monkeypatch):
    monkeypatch.setattr(ha, "MAX_IMAGE_BYTES", 100)
    with pytest.raises(ha.BadImage):
        client(fake_ha).image()


def test_environment_proxies_are_ignored(fake_ha, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    assert client(fake_ha).state() == fake_ha.state


def test_repr_hides_the_token(fake_ha):
    assert TOKEN not in repr(client(fake_ha))
