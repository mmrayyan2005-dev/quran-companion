"""
Signup -> confirmation email -> login flow, run against an in-memory SQLite
database with the email sending and DNS check replaced by fakes.
"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import auth as auth_module
from app.core.security import (
    create_access_token,
    create_email_token,
    decode_access_token,
    decode_email_token,
)
from app.db.config import settings
from app.db.session import Base, get_db
from app.main import app
from app.models.user_data import User
from app.services import email_service
from app.services.email_service import EmailSendError, build_verification_email, check_email_address


# ---------------------------------------------------------------- tokens --

def test_email_token_roundtrip():
    assert decode_email_token(create_email_token("7")) == "7"


def test_email_token_expired_is_rejected():
    assert decode_email_token(create_email_token("7", expires_delta=timedelta(seconds=-1))) is None


def test_login_token_cannot_be_used_as_email_token():
    assert decode_email_token(create_access_token("7")) is None


def test_email_token_cannot_be_used_to_log_in():
    assert decode_access_token(create_email_token("7")) is None


def test_garbage_email_token_is_rejected():
    assert decode_email_token("nope") is None


# ---------------------------------------------------------- email content --

def test_email_contains_link_and_both_formats():
    subject, text, html = build_verification_email("https://app.example/verify?token=abc")
    assert "Confirm" in subject
    assert "https://app.example/verify?token=abc" in text
    assert "https://app.example/verify?token=abc" in html


def test_link_points_to_frontend(monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://quran.example/")
    assert email_service.build_verification_link("t0k").startswith("https://quran.example/verify?token=")


def test_address_is_cleaned_and_lowercased(monkeypatch):
    monkeypatch.setattr(settings, "check_email_dns", False)
    assert check_email_address("Ali@Example.COM") == "ali@example.com"


@pytest.mark.parametrize("bad", ["not-an-email", "a@", "@b.com", "a b@c.com", "a@@b.com"])
def test_malformed_addresses_are_rejected(monkeypatch, bad):
    monkeypatch.setattr(settings, "check_email_dns", False)
    with pytest.raises(ValueError):
        check_email_address(bad)


def test_no_provider_in_production_refuses_to_send(monkeypatch):
    monkeypatch.setattr(settings, "brevo_api_key", "")
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "environment", "production")
    with pytest.raises(EmailSendError):
        email_service.send_verification_email("a@b.com", "tok")


def test_dev_mode_prints_link_instead_of_sending(monkeypatch, capsys):
    monkeypatch.setattr(settings, "brevo_api_key", "")
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "environment", "development")
    email_service.send_verification_email("a@b.com", "tok123")
    assert "tok123" in capsys.readouterr().out


# ------------------------------------------------------------- full flow --

@pytest.fixture()
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[User.__table__])
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    sent = []
    monkeypatch.setattr(settings, "check_email_dns", False)
    monkeypatch.setattr(auth_module, "send_verification_email", lambda to, token: sent.append((to, token)))

    app.dependency_overrides[get_db] = override_db
    c = TestClient(app)
    c.sent = sent
    c.Session = Session
    yield c
    app.dependency_overrides.clear()


def signup(client, email="ali@example.com", password="goodpassword1"):
    return client.post("/api/v1/auth/signup", json={"email": email, "password": password})


def login(client, email="ali@example.com", password="goodpassword1"):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


def test_signup_sends_email_and_creates_unverified_account(client):
    r = signup(client)
    assert r.status_code == 201
    assert len(client.sent) == 1 and client.sent[0][0] == "ali@example.com"
    db = client.Session()
    user = db.query(User).one()
    assert user.is_verified is False
    assert "ali@example.com" in r.json()["message"]


def test_cannot_log_in_before_confirming(client):
    signup(client)
    r = login(client)
    assert r.status_code == 403
    assert "confirm" in r.json()["detail"].lower()


def test_wrong_password_is_still_401_not_403(client):
    signup(client)
    assert login(client, password="wrongwrongwrong").status_code == 401


def test_confirming_via_link_activates_account_and_logs_in(client):
    signup(client)
    token = client.sent[0][1]
    r = client.post("/api/v1/auth/verify", json={"token": token})
    assert r.status_code == 200
    assert decode_access_token(r.json()["access_token"]) is not None
    assert login(client).status_code == 200


def test_confirming_twice_is_harmless(client):
    signup(client)
    token = client.sent[0][1]
    assert client.post("/api/v1/auth/verify", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify", json={"token": token}).status_code == 200


def test_bad_or_expired_link_is_rejected(client):
    assert client.post("/api/v1/auth/verify", json={"token": "junk"}).status_code == 400
    signup(client)
    expired = create_email_token("1", expires_delta=timedelta(seconds=-5))
    assert client.post("/api/v1/auth/verify", json={"token": expired}).status_code == 400


def test_login_token_is_not_accepted_as_confirmation_link(client):
    signup(client)
    assert client.post("/api/v1/auth/verify", json={"token": create_access_token("1")}).status_code == 400


def test_duplicate_confirmed_email_is_rejected_case_insensitively(client):
    signup(client)
    client.post("/api/v1/auth/verify", json={"token": client.sent[0][1]})
    assert signup(client, email="ALI@example.com").status_code == 409


def test_unconfirmed_signup_can_be_retried_after_cooldown(client, monkeypatch):
    signup(client)
    assert signup(client, password="anotherpassword9").status_code == 429  # too soon
    monkeypatch.setattr(settings, "resend_cooldown_seconds", 0)
    assert signup(client, password="anotherpassword9").status_code == 201
    assert len(client.sent) == 2
    client.post("/api/v1/auth/verify", json={"token": client.sent[1][1]})
    assert login(client, password="anotherpassword9").status_code == 200
    assert login(client, password="goodpassword1").status_code == 401  # old password replaced


def test_resend_respects_cooldown_and_hides_whether_account_exists(client, monkeypatch):
    unknown = client.post("/api/v1/auth/resend-verification", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200 and client.sent == []

    signup(client)
    assert client.post("/api/v1/auth/resend-verification", json={"email": "ali@example.com"}).status_code == 429
    monkeypatch.setattr(settings, "resend_cooldown_seconds", 0)
    assert client.post("/api/v1/auth/resend-verification", json={"email": "ali@example.com"}).status_code == 200
    assert len(client.sent) == 2


def test_failed_email_means_no_account(client, monkeypatch):
    def boom(to, token):
        raise EmailSendError("provider down")

    monkeypatch.setattr(auth_module, "send_verification_email", boom)
    r = signup(client)
    assert r.status_code == 503
    assert client.Session().query(User).count() == 0


def test_short_password_is_rejected(client):
    assert signup(client, password="short").status_code == 422


def test_invalid_email_is_rejected(client):
    assert signup(client, email="nope").status_code == 422
    assert client.Session().query(User).count() == 0
