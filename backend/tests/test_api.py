from datetime import UTC, datetime, timedelta

import pytest
from app import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def setup(tmp_path):
    c = TestClient(
        create_app(
            str(tmp_path / "test.sqlite3"),
            "test-secret-at-least-32-bytes-long",
            "admin@example.com",
            "admin-password",
        )
    )

    def login(email, password):
        return {
            "Authorization": "Bearer "
            + c.post(
                "/api/auth/login", json={"email": email, "password": password}
            ).json()["token"]
        }

    for email in ["user@example.com", "other@example.com"]:
        assert (
            c.post(
                "/api/auth/register", json={"email": email, "password": "password123"}
            ).status_code
            == 201
        )
    return (
        c,
        login("admin@example.com", "admin-password"),
        login("user@example.com", "password123"),
        login("other@example.com", "password123"),
    )


def event(c, a, **changes):
    data = dict(
        code="EV1",
        name="Music night",
        venue="Delhi",
        category="concert",
        date=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
        price=125.50,
        seats=5,
    )
    data.update(changes)
    return c.post("/api/events", json=data, headers=a)


def test_auth(setup):
    c, a, u, o = setup
    assert c.get("/api/events").status_code == 401
    assert event(c, u).status_code == 403
    assert (
        c.post(
            "/api/auth/login", json={"email": "user@example.com", "password": "wrong"}
        ).status_code
        == 401
    )
    assert (
        c.post(
            "/api/auth/register",
            json={"email": "user@example.com", "password": "password123"},
        ).status_code
        == 409
    )


def test_events(setup):
    c, a, u, o = setup
    e = event(c, a)
    assert e.status_code == 201
    i = e.json()["id"]
    assert event(c, a).status_code == 409
    assert event(c, a, code="EV2").status_code == 201
    assert c.put(f"/api/events/{i}", headers=a, json={"code": "EV2"}).status_code == 409
    assert (
        len(
            c.get(
                "/api/events/search?name=music&minPrice=100&maxPrice=130", headers=u
            ).json()
        )
        == 2
    )
    assert (
        c.post(f"/api/events/{i}/add-seats", headers=a, json={"seats": 3}).json()[
            "seats"
        ]
        == 8
    )
    assert c.delete(f"/api/events/{i}", headers=a).status_code == 204


@pytest.mark.parametrize("count", [0, -1, 1.5, 6, True, "2"])
def test_invalid_booking(setup, count):
    c, a, u, o = setup
    i = event(c, a).json()["id"]
    assert c.post(
        f"/api/events/{i}/book", headers=u, json={"tickets": count}
    ).status_code in (400, 422)
    assert c.get("/api/events", headers=u).json()[0]["seats"] == 5


def test_booking_cancel(setup):
    c, a, u, o = setup
    i = event(c, a).json()["id"]
    b = c.post(f"/api/events/{i}/book", headers=u, json={"tickets": 2})
    assert b.status_code == 201
    assert b.json()["totalPrice"] == 251
    j = b.json()["id"]
    assert c.get("/api/events", headers=u).json()[0]["seats"] == 3
    assert c.put(f"/api/events/{i}", headers=a, json={"price": 200}).status_code == 200
    assert c.get("/api/bookings/me", headers=u).json()[0]["totalPrice"] == 251
    assert c.post(f"/api/bookings/{j}/cancel", headers=o).status_code == 403
    assert c.post(f"/api/bookings/{j}/cancel", headers=u).status_code == 200
    assert c.post(f"/api/bookings/{j}/cancel", headers=u).status_code == 409
    assert c.get("/api/events", headers=u).json()[0]["seats"] == 5


def test_past(setup):
    c, a, u, o = setup
    i = event(c, a, date="2020-01-01T00:00:00Z").json()["id"]
    assert (
        c.post(f"/api/events/{i}/book", headers=u, json={"tickets": 1}).status_code
        == 400
    )
    assert c.get("/api/events", headers=u).json() == []


def test_concurrent(setup):
    from concurrent.futures import ThreadPoolExecutor

    c, a, u, o = setup
    i = event(c, a).json()["id"]
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda h: (
                    c.post(
                        f"/api/events/{i}/book", headers=h, json={"tickets": 4}
                    ).status_code
                ),
                [u, o],
            )
        )
    assert sorted(results) == [201, 400]


def test_cancel_after_start_and_delete_guard(setup):
    c, a, u, o = setup
    i = event(c, a).json()["id"]
    j = c.post(f"/api/events/{i}/book", headers=u, json={"tickets": 1}).json()["id"]
    assert c.delete(f"/api/events/{i}", headers=a).status_code == 409
    assert (
        c.put(
            f"/api/events/{i}", headers=a, json={"date": "2020-01-01T00:00:00Z"}
        ).status_code
        == 200
    )
    assert c.post(f"/api/bookings/{j}/cancel", headers=u).status_code == 400
    assert c.get("/api/bookings/me", headers=u).json()[0]["status"] == "confirmed"
    assert c.get("/api/bookings/me", headers=o).json() == []


def test_combined_search_filters_are_inclusive(setup):
    c, admin, user, _ = setup
    date = (datetime.now(UTC) + timedelta(days=4)).replace(microsecond=0)
    assert (
        event(
            c,
            admin,
            code="MATCH",
            name="Jazz Night",
            venue="City Hall",
            date=date.isoformat(),
            price=125.50,
        ).status_code
        == 201
    )
    decoys = [
        {"name": "Rock Night"},
        {"venue": "Town Hall"},
        {"category": "sports"},
        {"date": (date - timedelta(hours=1)).isoformat()},
        {"price": 125.49},
    ]
    for n, changes in enumerate(decoys):
        data = {"name": "Jazz Night", "venue": "City Hall", "date": date.isoformat()}
        data.update(changes)
        assert event(c, admin, code=f"DECOY-{n}", **data).status_code == 201
    result = c.get(
        "/api/events/search",
        headers=user,
        params={
            "name": "jazz",
            "venue": "city",
            "category": "CONCERT",
            "startDate": date.isoformat(),
            "endDate": date.isoformat(),
            "minPrice": "125.50",
            "maxPrice": "125.50",
        },
    )
    assert result.status_code == 200
    assert [item["code"] for item in result.json()] == ["MATCH"]


@pytest.mark.parametrize(
    "params",
    [
        {"minPrice": "20", "maxPrice": "10"},
        {"minPrice": "-1"},
        {"minPrice": "1.001"},
        {"startDate": "2035-10-02T00:00:00Z", "endDate": "2035-10-01T00:00:00Z"},
    ],
)
def test_invalid_search_ranges_are_explained(setup, params):
    c, _, user, _ = setup
    result = c.get("/api/events/search", params=params, headers=user)
    assert result.status_code == 422
    assert result.json()["detail"]


def test_admin_guards_and_missing_records(setup):
    c, admin, user, _ = setup
    eid = event(c, admin).json()["id"]
    assert (
        c.put(f"/api/events/{eid}", headers=user, json={"name": "Changed"}).status_code
        == 403
    )
    assert c.delete(f"/api/events/{eid}", headers=user).status_code == 403
    assert (
        c.post(
            f"/api/events/{eid}/add-seats", headers=user, json={"seats": 10}
        ).status_code
        == 403
    )
    assert (
        c.post(
            f"/api/events/{eid}/add-seats", headers=admin, json={"seats": 0}
        ).status_code
        == 422
    )
    assert (
        c.put(f"/api/events/{eid}", headers=admin, json={"price": -1}).status_code
        == 422
    )
    assert c.post("/api/bookings/9999/cancel", headers=user).status_code == 404
    assert (
        c.post("/api/events/9999/book", headers=user, json={"tickets": 1}).status_code
        == 404
    )
    assert c.get("/api/events", headers=user).json()[0]["seats"] == 5


def test_bookings_persist_across_app_restart(tmp_path):
    path = str(tmp_path / "persistent.sqlite3")
    secret = "test-secret-at-least-32-bytes-long"
    with TestClient(
        create_app(path, secret, "admin@example.com", "admin-password")
    ) as c:
        login = c.post(
            "/api/auth/login",
            json={"email": "admin@example.com", "password": "admin-password"},
        )
        admin = {"Authorization": "Bearer " + login.json()["token"]}
        registration = c.post(
            "/api/auth/register",
            json={"email": "buyer@example.com", "password": "password123"},
        )
        user = {"Authorization": "Bearer " + registration.json()["token"]}
        saved_event = event(c, admin).json()
        booking = c.post(
            f"/api/events/{saved_event['id']}/book", headers=user, json={"tickets": 5}
        ).json()
    with TestClient(create_app(path, secret)) as restarted:
        result = restarted.get("/api/bookings/me", headers=user)
        assert result.status_code == 200
        assert result.json()[0] == {
            **booking,
            "name": "Music night",
            "venue": "Delhi",
            "date": saved_event["date"],
        }
        assert restarted.get("/api/events", headers=user).json()[0]["seats"] == 0


def test_production_factory_uses_database_and_bootstrap_settings(tmp_path, monkeypatch):
    from app import production_app

    db_path = tmp_path / "configured.sqlite3"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("JWT_SECRET", "production-test-secret-at-least-32-bytes")
    monkeypatch.setenv("ADMIN_EMAIL", "configured@example.test")
    monkeypatch.setenv("ADMIN_PASSWORD", "configured-admin-password")
    with TestClient(production_app()) as client:
        response = client.post(
            "/api/auth/login",
            json={
                "email": "configured@example.test",
                "password": "configured-admin-password",
            },
        )
        assert response.status_code == 200
        assert response.json()["role"] == "admin"
    assert db_path.is_file()
