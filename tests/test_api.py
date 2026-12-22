"""The JSON API, and the figures behind the charts."""

from datetime import timedelta

from household.clock import today
from household.models import Approval
from household.services import lifecycle


def body(world, **changes):
    return {
        "service_id": world.plumbing.id,
        "scheduled_date": (today() + timedelta(days=3)).isoformat(),
        "slot": "morning",
        **changes,
    }


def test_the_catalogue_is_public(client, world):
    world.professional()
    world.professional("sunil", approval=Approval.PENDING)
    names = [s["name"] for s in client.get("/api/v1/services").json["services"]]
    assert names == ["Home cleaning", "Plumbing"]
    one = client.get(f"/api/v1/services/{world.plumbing.id}").json
    assert one["packages"][0]["price"] == 900
    people = client.get("/api/v1/professionals").json["professionals"]
    assert [p["name"] for p in people] == ["Ravi"]
    assert not {"phone", "address", "email"} & set(people[0])


def test_errors_are_json(client, world):
    for url, code in [
        ("/api/v1/requests", 401),
        ("/api/v1/services/999", 404),
        ("/api/v1/nothing-here", 404),
        ("/api/v1/services?pin=1", 400),
    ]:
        response = client.get(url)
        assert response.status_code == code, url
        assert "error" in response.json


def test_a_customer_books_through_the_api(world):
    customer = world.customer()
    world.professional()
    client = world.sign_in(customer)
    response = client.post("/api/v1/requests", json=body(world, notes="Drips"))
    assert response.status_code == 201
    assert response.json["price"] == 250
    assert response.json["address"] == customer.address
    assert client.get(response.location).json == response.json
    assert client.get("/api/v1/requests").json["total"] == 1


def test_api_bookings_follow_the_same_rules(world):
    world.professional()
    client = world.sign_in(world.customer())
    bad = [
        body(world, scheduled_date="2020-01-01"),
        body(world, slot="midnight"),
        body(world, service_id="1"),
        body(world, service_id=True),
        body(world, service_id=999),
        body(world, package_id=world.cleaning.packages[0].id),
        {},
        [],
    ]
    for item in bad:
        assert client.post("/api/v1/requests", json=item).status_code == 400, item
    assert client.get("/api/v1/requests").json["total"] == 0


def test_free_times_follow_the_area_and_the_diary(client, world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    world.professional("far", pin_code="560001")
    world.assigned(world.customer(), ravi)
    url = f"/api/v1/availability?service_id={world.plumbing.id}&pin=600036"
    found = client.get(url).json
    assert {p["name"] for p in found["professionals"]} == {"Ravi", "Sunil"}
    day = (today() + timedelta(days=2)).isoformat()
    assert found["times"][str(ravi.id)][day] == ["afternoon", "evening"]
    assert found["times"][str(sunil.id)][day] == ["morning", "afternoon", "evening"]
    assert found["times"]["0"][day] == ["morning", "afternoon", "evening"]
    assert client.get("/api/v1/availability?pin=600036").status_code == 400


def test_only_customers_can_book(world):
    for person in (world.professional(), world.admin()):
        response = world.sign_in(person).post("/api/v1/requests", json=body(world))
        assert response.status_code == 403


def test_request_lists_are_limited_to_what_each_person_may_see(world):
    asha, bela = world.customer("asha"), world.customer("bela")
    ravi = world.professional()
    world.assigned(asha, ravi)
    world.request(bela)
    world.request(bela, service=world.cleaning)
    totals = {
        person.full_name: world.sign_in(person).get("/api/v1/requests").json["total"]
        for person in (asha, bela, ravi)
    }
    assert totals == {"Asha": 1, "Bela": 2, "Ravi": 2}
    admin = world.sign_in(world.admin())
    assert admin.get("/api/v1/requests").json["total"] == 3
    assert admin.get("/api/v1/requests?status=assigned").json["total"] == 1
    assert admin.get("/api/v1/requests?status=lost").status_code == 400


def test_summary_figures(world):
    asha, bela = world.customer("asha"), world.customer("bela")
    ravi = world.professional()
    done = world.closed(asha, ravi)
    lifecycle.save_review(done, asha, 4, "")
    lifecycle.pay(done, asha, "4242424242424242")
    world.request(bela)

    admin = world.sign_in(world.admin()).get("/api/v1/summary").json
    assert dict(zip(*admin["requests_by_status"].values(), strict=True)) == {
        "Requested": 1,
        "Assigned": 0,
        "Closed": 1,
        "Rejected": 0,
        "Cancelled": 0,
    }
    assert admin["ratings"]["values"] == [0, 1, 0, 0, 0]
    assert admin["requests_by_week"]["values"][-1] == 2
    assert admin["paid_by_service"] == {"labels": ["Plumbing"], "values": [250]}

    worker = world.sign_in(ravi).get("/api/v1/summary").json
    assert sum(worker["requests_by_status"]["values"]) == 1
    customer = world.sign_in(bela).get("/api/v1/summary").json
    assert customer["paid_by_service"]["values"] == []
