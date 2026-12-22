"""Demo data. Every person, address, phone number and review here is made up."""

import random
from datetime import datetime, time, timedelta

from flask import current_app
from werkzeug.security import generate_password_hash

from .clock import today, utcnow
from .errors import InvalidInput
from .extensions import db
from .models import (
    Approval,
    Customer,
    Document,
    Package,
    Payment,
    Professional,
    RequestEvent,
    Review,
    Role,
    Service,
    ServiceRequest,
    Slot,
    Status,
    User,
)

DEMO_LOGINS = {
    "Customer": "customer@demo.example",
    "Professional": "professional@demo.example",
    "Admin": "admin@demo.example",
}

# name, icon, base price, minutes, description, [(package, price, minutes, description)]
SERVICES = [
    (
        "AC repair",
        "snow",
        499,
        60,
        "Cooling problems, leaks and yearly servicing for split and window units.",
        [
            ("Split AC service", 699, 60, "Filter, coil and drain cleaning with a cooling check."),
            ("Gas refill", 2499, 90, "Leak test, then a full refill of refrigerant."),
            ("AC installation", 1499, 120, "Mounting and first run of a new split unit."),
        ],
    ),
    (
        "Appliance repair",
        "tv",
        349,
        60,
        "Washing machines, fridges, microwaves and geysers looked at in your home.",
        [
            (
                "Washing machine check",
                399,
                60,
                "Finds the fault and gives a price before any repair.",
            ),
            ("Fridge check", 399, 60, "Cooling, door seal and compressor check."),
        ],
    ),
    (
        "Carpentry",
        "hammer",
        399,
        90,
        "Doors, hinges, shelves and furniture, fixed or assembled.",
        [
            ("Furniture assembly", 599, 90, "One bed, wardrobe or desk put together."),
            ("Door and lock repair", 449, 60, "Stuck doors, loose hinges and new locks."),
        ],
    ),
    (
        "Electrical work",
        "lightning",
        299,
        45,
        "Switches, fans, lights and tripping circuits, handled safely.",
        [
            ("Fan installation", 349, 45, "One ceiling or wall fan fitted and tested."),
            ("Switchboard repair", 299, 45, "Loose, sparking or dead points replaced."),
            ("Home safety check", 799, 90, "Earthing, load and wiring checked in every room."),
        ],
    ),
    (
        "Gardening",
        "flower",
        349,
        90,
        "Balcony and terrace plants potted, pruned and kept alive.",
        [
            ("Balcony tidy-up", 449, 90, "Pruning, weeding and fresh soil for up to 20 pots."),
        ],
    ),
    (
        "Home cleaning",
        "bucket",
        599,
        180,
        "A thorough clean of the whole home, with supplies included.",
        [
            (
                "Kitchen deep clean",
                1199,
                180,
                "Degreasing of the hob, chimney, tiles and cabinets.",
            ),
            ("Bathroom deep clean", 549, 60, "Scale and stains removed from one bathroom."),
            (
                "Full home, 2 bedrooms",
                2999,
                360,
                "Every room, two bathrooms, the kitchen and balcony.",
            ),
            ("Sofa shampoo", 799, 90, "Up to five seats, washed and vacuumed."),
        ],
    ),
    (
        "Moving help",
        "truck",
        899,
        180,
        "Packing, lifting and loading for a move within the city.",
        [
            ("One room", 1499, 180, "Two helpers and packing material for a single room."),
        ],
    ),
    (
        "Painting",
        "brush",
        799,
        240,
        "Walls repaired, primed and painted, with floors covered first.",
        [
            ("One wall", 1299, 240, "A feature wall in a colour you choose."),
            ("Damp patch repair", 999, 180, "Scraping, sealing and repainting a damp area."),
        ],
    ),
    (
        "Pest control",
        "bug",
        699,
        60,
        "Treatments that are safe once dry for children and pets.",
        [
            ("Cockroach treatment", 899, 60, "Gel treatment for the kitchen and bathrooms."),
            ("Termite treatment", 2799, 180, "Drilling and sealing along affected walls."),
        ],
    ),
    (
        "Plumbing",
        "droplet",
        249,
        45,
        "Leaks, blocked drains, taps and tanks.",
        [
            ("Tap replacement", 299, 30, "One tap or mixer swapped. The tap itself is extra."),
            ("Blocked drain", 449, 60, "Kitchen or bathroom drain cleared."),
            ("Water tank cleaning", 999, 120, "Up to 1,000 litres, scrubbed and disinfected."),
        ],
    ),
    (
        "Salon at home",
        "scissors",
        399,
        60,
        "Haircuts and grooming without leaving the house.",
        [
            ("Haircut", 399, 45, "Wash, cut and dry."),
            ("Pedicure and manicure", 899, 75, "Hands and feet, with sterilised tools."),
        ],
    ),
    (
        "Water purifier service",
        "tools",
        299,
        45,
        "Filter changes and checks for RO and UV purifiers.",
        [
            ("Filter change", 1299, 60, "New filter set, with water tested before and after."),
        ],
    ),
]

AREAS = {
    "Chennai": [
        ("Lake View Street", "600020"),
        ("Third Cross Road", "600036"),
        ("Temple Tank Road", "600004"),
    ],
    "Bengaluru": [
        ("Jacaranda Avenue", "560038"),
        ("Old Market Lane", "560004"),
        ("Ring Road West", "560085"),
    ],
    "Pune": [("Hillside Path", "411004"), ("Station Approach", "411001"), ("Garden Row", "411038")],
}

# name, service, city, years, description
PROFESSIONALS = [
    (
        "Ravi Menon",
        "Plumbing",
        "Chennai",
        11,
        "Leaks and low pressure are what I do most. I bring common parts, so most jobs finish in one visit.",
    ),
    (
        "Farida Sheikh",
        "Home cleaning",
        "Chennai",
        6,
        "I run a team of two. We bring our own supplies and leave the kitchen ready to cook in.",
    ),
    (
        "Suresh Pillai",
        "AC repair",
        "Chennai",
        14,
        "Trained on inverter units. I show you the fault before I quote for any repair.",
    ),
    (
        "Lakshmi Anand",
        "Salon at home",
        "Chennai",
        8,
        "Haircuts for all ages, including children who hate haircuts.",
    ),
    (
        "Joseph Kurian",
        "Electrical work",
        "Chennai",
        17,
        "Licensed electrician. I test every point I touch and explain what I changed.",
    ),
    (
        "Nadeem Akhtar",
        "Carpentry",
        "Bengaluru",
        9,
        "Flat-pack furniture, wardrobes and doors that will not close.",
    ),
    (
        "Kavya Shetty",
        "Home cleaning",
        "Bengaluru",
        4,
        "Careful with wooden floors and stone counters. Pets are no problem.",
    ),
    (
        "Prakash Gowda",
        "Plumbing",
        "Bengaluru",
        7,
        "Blocked drains, tanks and pumps. I clean up before I leave.",
    ),
    (
        "Anita Rao",
        "Gardening",
        "Bengaluru",
        5,
        "I help balcony gardens survive the summer. Happy to teach you as I go.",
    ),
    (
        "Deepak Joshi",
        "Painting",
        "Pune",
        12,
        "Neat edges and covered floors. I start with a small test patch of your colour.",
    ),
    (
        "Sameer Kulkarni",
        "Appliance repair",
        "Pune",
        10,
        "Washing machines and fridges of every common make.",
    ),
    (
        "Meena Patil",
        "Pest control",
        "Pune",
        6,
        "Low-smell treatments. I tell you exactly which rooms to keep closed, and for how long.",
    ),
    (
        "Vikram Deshmukh",
        "Electrical work",
        "Pune",
        3,
        "Fans, lights and switchboards. Evening visits are fine.",
    ),
    (
        "Imran Qureshi",
        "Moving help",
        "Bengaluru",
        8,
        "Two helpers and a small van. Everything is wrapped before it is lifted.",
    ),
    (
        "Gita Subramanian",
        "Water purifier service",
        "Chennai",
        5,
        "RO and UV purifiers. I test the water in front of you.",
    ),
]

# name, service, city, years, description, approval, note
UNAPPROVED = [
    (
        "Arjun Nair",
        "Plumbing",
        "Chennai",
        2,
        "Finished my trade certificate last year and worked with a contractor since.",
        Approval.PENDING,
        None,
    ),
    (
        "Sunita Bhosale",
        "Home cleaning",
        "Pune",
        7,
        "Deep cleaning for flats and small offices.",
        Approval.PENDING,
        None,
    ),
    (
        "Manoj Hegde",
        "AC repair",
        "Bengaluru",
        4,
        "Service and gas refills for split units.",
        Approval.PENDING,
        None,
    ),
    (
        "Rakesh Yadav",
        "Painting",
        "Pune",
        1,
        "Interior walls and small repairs.",
        Approval.REJECTED,
        "The scan is too blurred to read. Please upload a clearer copy.",
    ),
]

CUSTOMERS = [
    ("Priya Raman", "Chennai"),
    ("Aditya Sen", "Chennai"),
    ("Neha Kapoor", "Bengaluru"),
    ("Thomas Varghese", "Chennai"),
    ("Sana Mirza", "Pune"),
    ("Rohan Desai", "Pune"),
    ("Divya Krishnan", "Bengaluru"),
    ("Harish Iyer", "Chennai"),
]

NOTES = [
    "The gate code is on the intercom. Please ring once.",
    "It has been like this for about a week.",
    "Second floor, no lift.",
    "",
    "Please call before you start.",
    "There is a dog, but it is friendly.",
    "",
]

# rating, remarks
REVIEWS = [
    (5, "On time, tidy, and explained what had gone wrong."),
    (5, "Fixed in half an hour. Would book again."),
    (4, "Good work. Arrived a little late but called ahead."),
    (5, "Very careful with the furniture."),
    (4, "Did what was asked at the price shown."),
    (3, "The job is done, but I had to ask for the mess to be cleared."),
    (5, "Patient with my many questions."),
    (4, ""),
    (2, "Had to come back a second time to finish."),
    (5, ""),
]


def sample_document(name: str) -> bytes:
    """A one-page PDF that is clearly marked as a sample."""
    lines = ["SAMPLE DOCUMENT", f"Name: {name}", "Made up for the demo. Not a real certificate."]
    text = " ".join(f"({line}) Tj 0 -28 Td" for line in lines)
    stream = f"BT /F1 18 Tf 60 760 Td {text} ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n"
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return pdf + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % table


class _Seeder:
    def __init__(self, password_hash: str):
        self.password_hash = password_hash
        self.random = random.Random(7)  # the same demo data every time
        self.phone = 6000000000
        self.reviews = 0

    def user(self, email: str, role: Role, days_ago: int) -> User:
        user = User(
            email=email,
            password_hash=self.password_hash,
            role=role,
            created_at=utcnow() - timedelta(days=days_ago),
        )
        db.session.add(user)
        return user

    def contact(self, city: str) -> dict:
        self.phone += 1
        street, pin_code = self.random.choice(AREAS[city])
        return {
            "phone": str(self.phone),
            "address": f"{self.random.randint(2, 98)} {street}",
            "city": city,
            "pin_code": pin_code,
        }

    @staticmethod
    def email(name: str) -> str:
        return name.lower().replace(" ", ".") + "@people.example"

    def services(self) -> dict[str, Service]:
        found = {}
        for name, icon, price, minutes, description, packages in SERVICES:
            service = Service(
                name=name,
                icon=icon,
                base_price=price,
                duration_minutes=minutes,
                description=description,
            )
            service.packages = [
                Package(name=n, price=p, duration_minutes=m, description=d)
                for n, p, m, d in packages
            ]
            db.session.add(service)
            found[name] = service
        return found

    def professional(self, row, services, email=None, approval=Approval.APPROVED, note=None):
        name, service, city, years, description = row
        document = sample_document(name)
        person = Professional(
            user=self.user(
                email or self.email(name), Role.PROFESSIONAL, self.random.randint(70, 200)
            ),
            service=services[service],
            full_name=name,
            experience_years=years,
            description=description,
            approval=approval,
            approval_note=note,
            reviewed_at=None if approval == Approval.PENDING else utcnow() - timedelta(days=60),
            **self.contact(city),
        )
        person.document = Document(
            filename="sample-certificate.pdf",
            content_type="application/pdf",
            size_bytes=len(document),
            data=document,
        )
        return person

    def customer(self, name: str, city: str, email=None) -> Customer:
        return Customer(
            user=self.user(email or self.email(name), Role.CUSTOMER, self.random.randint(60, 180)),
            full_name=name,
            **self.contact(city),
        )

    def request(self, customer, service, status, *, professional=None, requested, visit, paid=True):
        """`requested` and `visit` are days from today; negative numbers are in the past."""
        package = self.random.choice([None, *service.packages])
        at = datetime.combine(
            today() + timedelta(days=requested), time(self.random.randint(3, 13), 20)
        )
        at = min(at, utcnow() - timedelta(minutes=20))
        row = ServiceRequest(
            customer=customer,
            service=service,
            package=package,
            professional=professional,
            status=status,
            scheduled_date=today() + timedelta(days=visit),
            slot=self.random.choice(list(Slot)),
            address=customer.address,
            city=customer.city,
            pin_code=customer.pin_code,
            price=package.price if package else service.base_price,
            notes=self.random.choice(NOTES),
            date_of_request=at,
        )
        db.session.add(row)
        asked = f"any {service.name} professional"
        if professional and status in (Status.REJECTED, Status.REQUESTED):
            asked = professional.full_name
        self.event(row, customer.user, f"{customer.full_name} sent the request to {asked}", at)

        if status in (Status.ASSIGNED, Status.CLOSED):
            accepted = min(at + timedelta(hours=2), utcnow() - timedelta(minutes=10))
            self.event(
                row, professional.user, f"{professional.full_name} accepted the job", accepted
            )
        elif status == Status.REJECTED:
            self.event(
                row,
                professional.user,
                f"{professional.full_name} could not take the job",
                at + timedelta(hours=3),
            )
        elif status == Status.CANCELLED:
            self.event(
                row,
                customer.user,
                f"{customer.full_name} cancelled the request",
                at + timedelta(hours=5),
            )

        if status == Status.CLOSED:
            done = datetime.combine(row.scheduled_date, time(11, 15))
            row.date_of_completion = done
            self.event(row, professional.user, f"{professional.full_name} closed the job", done)
            if paid:
                self.finish(row, customer, professional, done)
        return row

    @staticmethod
    def event(row, actor, message, at):
        event = RequestEvent(message=message, created_at=at)
        event.actor_id = actor.id
        row.events.append(event)

    def finish(self, row, customer, professional, done):
        rating, remarks = REVIEWS[self.reviews % len(REVIEWS)]
        self.reviews += 1
        later = done + timedelta(hours=1)
        row.review = Review(
            professional=professional, rating=rating, remarks=remarks, created_at=later
        )
        self.event(
            row, customer.user, f"{customer.full_name} rated the job {rating} out of 5", later
        )
        row.payment = Payment(
            amount=row.price,
            card_last4="4242",
            reference=f"AZ-DEMO{self.reviews:04d}",
            paid_at=later,
        )
        self.event(row, customer.user, f"{customer.full_name} paid ₹{row.price:,}", later)


def reset_demo() -> None:
    """Delete everything and add the demo data, as one change."""
    password = current_app.config["DEMO_PASSWORD"]
    if not password:
        raise InvalidInput("Set DEMO_PASSWORD first. Copying .env.example to .env does this.")

    for table in reversed(db.metadata.sorted_tables):
        db.session.execute(table.delete())
    db.session.expunge_all()

    seeder = _Seeder(generate_password_hash(password))
    services = seeder.services()
    seeder.user(DEMO_LOGINS["Admin"], Role.ADMIN, 240)

    professionals = [
        seeder.professional(row, services, DEMO_LOGINS["Professional"] if n == 0 else None)
        for n, row in enumerate(PROFESSIONALS)
    ]
    for *row, approval, note in UNAPPROVED:
        db.session.add(seeder.professional(row, services, approval=approval, note=note))
    customers = [
        seeder.customer(name, city, DEMO_LOGINS["Customer"] if n == 0 else None)
        for n, (name, city) in enumerate(CUSTOMERS)
    ]
    db.session.add_all([*professionals, *customers])
    db.session.flush()

    _add_requests(seeder, services, professionals, customers)
    db.session.commit()


def _add_requests(seeder, services, professionals, customers) -> None:
    pick = seeder.random

    # Eight weeks of finished work across the platform.
    for number in range(34):
        professional = professionals[number % len(professionals)]
        nearby = [c for c in customers if c.city == professional.city]
        requested = -54 + number * 3 // 2
        seeder.request(
            pick.choice(nearby),
            professional.service,
            Status.CLOSED,
            professional=professional,
            requested=requested,
            visit=requested + pick.randint(1, 3),
        )

    # What the three demo accounts see when they sign in.
    priya, aditya, neha, thomas, sana, rohan, divya, harish = customers
    ravi, farida, suresh, lakshmi, joseph, nadeem = professionals[:6]
    add = seeder.request
    add(
        priya,
        services["Home cleaning"],
        Status.CLOSED,
        professional=farida,
        requested=-5,
        visit=-2,
        paid=False,
    )
    add(priya, services["Plumbing"], Status.ASSIGNED, professional=ravi, requested=-1, visit=0)
    add(
        priya,
        services["Salon at home"],
        Status.REJECTED,
        professional=lakshmi,
        requested=-2,
        visit=2,
    )
    add(priya, services["AC repair"], Status.REQUESTED, requested=0, visit=4)
    add(priya, services["Painting"], Status.CANCELLED, requested=-12, visit=-8)
    add(aditya, services["Plumbing"], Status.ASSIGNED, professional=ravi, requested=-2, visit=2)
    add(thomas, services["Plumbing"], Status.REQUESTED, professional=ravi, requested=0, visit=1)
    add(harish, services["Plumbing"], Status.REQUESTED, requested=0, visit=3)
    add(neha, services["Plumbing"], Status.REQUESTED, requested=-1, visit=5)

    add(neha, services["Carpentry"], Status.ASSIGNED, professional=nadeem, requested=-3, visit=1)
    add(aditya, services["AC repair"], Status.ASSIGNED, professional=suresh, requested=-1, visit=1)
    add(
        thomas,
        services["Electrical work"],
        Status.REJECTED,
        professional=joseph,
        requested=-6,
        visit=-3,
    )
    add(sana, services["Pest control"], Status.REQUESTED, requested=-1, visit=2)
    add(rohan, services["Appliance repair"], Status.CANCELLED, requested=-20, visit=-17)
    add(divya, services["Gardening"], Status.REQUESTED, requested=0, visit=6)
