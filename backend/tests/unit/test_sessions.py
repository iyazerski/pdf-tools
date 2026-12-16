from pdf_tools.domain.sessions import Sessions


def test_token_signature_and_expiration() -> None:
    sessions = Sessions("admin", "secret", b"key")
    token = sessions.issue(100)

    assert sessions.valid(token, 100)
    assert not sessions.valid(token, 100 + 86400)
    assert not sessions.valid(token + "x", 100)
    assert not Sessions("admin", "secret", b"different").valid(token, 100)
