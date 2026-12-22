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
    Notification,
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

# name: (icon, base price, minutes, description, first visit, what happens, always included, packages)
SERVICES = {
    "AC repair": (
        "snow",
        499,
        60,
        "Cooling problems, leaks and yearly servicing for split and window units.",
        "AC check-up",
        "Finds out why it is not cooling and fixes small faults on the spot.",
        ["Gas pressure and cooling test", "Filter wash", "A price before any big repair"],
        [
            ("Split AC service", 699, 60, "Filter, coil and drain cleaned, then a cooling check."),
            ("Gas refill", 2499, 90, "Leak test, then a full refill of refrigerant."),
            ("AC installation", 1499, 120, "Mounting and first run of a new split unit."),
        ],
    ),
    "Appliance repair": (
        "tv",
        349,
        60,
        "Washing machines, fridges, microwaves and geysers repaired in your home.",
        "Appliance check-up",
        "Finds the fault in one appliance and tells you what the repair costs.",
        ["Full fault check", "A price before any repair", "Old parts shown to you"],
        [
            ("Washing machine repair", 599, 90, "Drum, drain or spin problems. Parts are extra."),
            ("Fridge repair", 649, 90, "Cooling, door seal and compressor. Parts are extra."),
        ],
    ),
    "Carpentry": (
        "hammer",
        399,
        90,
        "Doors, hinges, shelves and furniture, fixed or assembled.",
        "Carpenter for 90 minutes",
        "Small jobs from your list: a loose hinge, a shelf, a sticking drawer.",
        ["Common screws and hinges", "Drill and tools", "Sawdust cleared away"],
        [
            ("Furniture assembly", 599, 90, "One bed, wardrobe or desk put together."),
            ("Door lock change", 449, 60, "Old lock out, new lock in. The lock itself is extra."),
        ],
    ),
    "Electrical work": (
        "lightning",
        299,
        45,
        "Switches, fans, lights and tripping circuits, handled safely.",
        "Electrician visit",
        "One problem found and fixed, such as a dead socket or a tripping switch.",
        ["Power switched off safely first", "Every repaired point tested", "Common fuses and wire"],
        [
            ("Fan installation", 349, 45, "One ceiling or wall fan fitted and tested."),
            ("Switchboard repair", 399, 60, "Loose, sparking or dead points replaced."),
            ("Home safety check", 799, 90, "Earthing, load and wiring checked in every room."),
        ],
    ),
    "Gardening": (
        "flower",
        349,
        90,
        "Balcony and terrace plants potted, pruned and kept alive.",
        "Gardener for 90 minutes",
        "Watering, pruning and advice on the plants you already have.",
        ["Hand tools", "Plant food for up to 10 pots", "Cuttings taken away"],
        [
            ("Balcony tidy-up", 449, 90, "Pruning, weeding and fresh soil for up to 20 pots."),
            (
                "New balcony garden",
                1899,
                180,
                "Ten plants chosen, potted and arranged for your light.",
            ),
        ],
    ),
    "Home cleaning": (
        "bucket",
        599,
        180,
        "A thorough clean of the whole home, with supplies included.",
        "Three-hour clean",
        "Floors, dusting, kitchen top and one bathroom.",
        ["All cleaning supplies", "Vacuum cleaner", "Rubbish taken out"],
        [
            (
                "Kitchen deep clean",
                1199,
                180,
                "Grease removed from the hob, chimney, tiles and cabinets.",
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
    "Moving help": (
        "truck",
        899,
        180,
        "Packing, lifting and loading for a move within the city.",
        "Two helpers for 3 hours",
        "Lifting and loading, up or down the stairs. You bring the vehicle.",
        ["Ropes and blankets", "Furniture taken apart if needed", "Two people"],
        [
            ("One-room move", 2499, 240, "Two helpers, a small van and packing for one room."),
        ],
    ),
    "Painting": (
        "brush",
        799,
        240,
        "Walls repaired, primed and painted, with floors covered first.",
        "Touch-up visit",
        "Scuffs, small cracks and nail holes filled and painted over.",
        ["Floors and furniture covered", "Filler and sandpaper", "Brushes and rollers"],
        [
            ("One wall", 1299, 240, "A feature wall in a colour you choose."),
            ("Damp patch repair", 999, 180, "Scraped, sealed and repainted."),
        ],
    ),
    "Pest control": (
        "bug",
        699,
        60,
        "Treatments that are safe for children and pets once dry.",
        "General spray",
        "One treatment for ants, spiders and silverfish in the whole home.",
        ["Low-smell products", "A list of rooms to keep closed", "Free repeat within 15 days"],
        [
            ("Cockroach treatment", 899, 60, "Gel treatment for the kitchen and bathrooms."),
            ("Termite treatment", 2799, 180, "Drilling and sealing along affected walls."),
        ],
    ),
    "Plumbing": (
        "droplet",
        249,
        45,
        "Leaks, blocked drains, taps and tanks.",
        "Plumber visit",
        "One leak or fault found and fixed. Bigger work gets a price first.",
        ["Washers, tape and sealant", "Water pressure check", "Floor wiped dry afterwards"],
        [
            ("Tap replacement", 299, 30, "One tap or mixer swapped. The tap itself is extra."),
            ("Blocked drain", 449, 60, "Kitchen or bathroom drain cleared."),
            ("Water tank cleaning", 999, 120, "Up to 1,000 litres, scrubbed and disinfected."),
        ],
    ),
    "Salon at home": (
        "scissors",
        399,
        45,
        "Haircuts and grooming without leaving the house.",
        "Haircut",
        "Wash, cut and dry for one person.",
        ["Fresh towels and cape", "Sterilised tools", "Hair swept up"],
        [
            ("Haircut and beard trim", 549, 60, "Wash, cut, beard shaped and dried."),
            ("Pedicure and manicure", 899, 75, "Hands and feet, with polish if you like."),
        ],
    ),
    "Water purifier service": (
        "tools",
        299,
        45,
        "Filter changes and checks for RO and UV purifiers.",
        "Purifier check-up",
        "Water tested, filters rinsed and leaks stopped.",
        ["Water tested in front of you", "Filter housing cleaned", "Works with every major brand"],
        [
            ("Filter change", 1299, 60, "New filter set, with water tested before and after."),
        ],
    ),
}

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

# service: [(name, city, years, description)]
PROFESSIONALS = {
    "Plumbing": [
        (
            "Ravi Menon",
            "Chennai",
            11,
            "Leaks and low pressure are what I do most. I bring common parts, so most jobs finish in one visit.",
        ),
        (
            "Selvam Raj",
            "Chennai",
            6,
            "Bathrooms, tanks and motors. I explain the problem before I open anything.",
        ),
        (
            "Prakash Gowda",
            "Bengaluru",
            7,
            "Blocked drains, tanks and pumps. I clean up before I leave.",
        ),
        ("Nitin Pawar", "Pune", 9, "Old buildings with old pipes are my speciality."),
    ],
    "Home cleaning": [
        (
            "Farida Sheikh",
            "Chennai",
            6,
            "I run a team of two. We bring our own supplies and leave the kitchen ready to cook in.",
        ),
        (
            "Mary Fernandes",
            "Chennai",
            9,
            "Slow and thorough. Tell me what bothers you most and I start there.",
        ),
        (
            "Kavya Shetty",
            "Bengaluru",
            4,
            "Careful with wooden floors and stone counters. Pets are no problem.",
        ),
        (
            "Rekha Jadhav",
            "Pune",
            8,
            "Kitchens are my favourite. I like seeing old tiles shine again.",
        ),
    ],
    "AC repair": [
        (
            "Suresh Pillai",
            "Chennai",
            14,
            "Trained on inverter units. I show you the fault before I quote for any repair.",
        ),
        (
            "Abdul Rahman",
            "Bengaluru",
            5,
            "Service and gas refills for split units. I wear shoe covers indoors.",
        ),
        ("Yogesh Shinde", "Pune", 10, "Window and split units of every age."),
    ],
    "Salon at home": [
        (
            "Lakshmi Anand",
            "Chennai",
            8,
            "Haircuts for all ages, including children who hate haircuts.",
        ),
        (
            "Pooja Hegde",
            "Bengaluru",
            5,
            "Short cuts and beard trims. I bring everything, even the mirror.",
        ),
        ("Sneha Kale", "Pune", 7, "Relaxed haircuts and nail care. No hurry, no upselling."),
    ],
    "Electrical work": [
        (
            "Joseph Kurian",
            "Chennai",
            17,
            "Licensed electrician. I test every point I touch and explain what I changed.",
        ),
        (
            "Manjunath Reddy",
            "Bengaluru",
            12,
            "Wiring faults others could not find. I enjoy the puzzle.",
        ),
        ("Vikram Deshmukh", "Pune", 3, "Fans, lights and switchboards. Evening visits are fine."),
    ],
    "Carpentry": [
        (
            "Ganesh Kumar",
            "Chennai",
            13,
            "Doors that stick in the monsoon, wardrobes, and shelves that stay level.",
        ),
        (
            "Nadeem Akhtar",
            "Bengaluru",
            9,
            "Flat-pack furniture, wardrobes and doors that will not close.",
        ),
        ("Amol Sutar", "Pune", 15, "Third-generation carpenter. Repairs before replacements."),
    ],
    "Gardening": [
        (
            "Bhavani Rajan",
            "Chennai",
            6,
            "Terrace gardens that survive the heat. I pick plants that suit your sun.",
        ),
        (
            "Anita Rao",
            "Bengaluru",
            5,
            "I help balcony gardens through the summer. Happy to teach you as I go.",
        ),
        ("Kiran More", "Pune", 4, "Herbs, flowers and vegetables in small spaces."),
    ],
    "Painting": [
        ("Murugan Velu", "Chennai", 16, "Damp walls near the sea are what I know best."),
        (
            "Srinivas Naik",
            "Bengaluru",
            8,
            "Straight lines, two full coats, and no drips on your floor.",
        ),
        (
            "Deepak Joshi",
            "Pune",
            12,
            "Neat edges and covered floors. I start with a small test patch of your colour.",
        ),
    ],
    "Appliance repair": [
        (
            "Karthik Subbu",
            "Chennai",
            7,
            "Washing machines and microwaves. Most repairs are done the same day.",
        ),
        ("Ramesh Babu", "Bengaluru", 11, "Fridges, geysers and washing machines."),
        ("Sameer Kulkarni", "Pune", 10, "Washing machines and fridges of every common make."),
    ],
    "Pest control": [
        ("Dinesh Mohan", "Chennai", 9, "I find where they come in, so they do not come back."),
        ("Shilpa Nair", "Bengaluru", 5, "Treatments planned around children, pets and allergies."),
        (
            "Meena Patil",
            "Pune",
            6,
            "Low-smell treatments. I tell you exactly which rooms to keep closed, and for how long.",
        ),
    ],
    "Moving help": [
        (
            "Anwar Basha",
            "Chennai",
            10,
            "Two strong helpers and plenty of blankets. Nothing gets dragged.",
        ),
        (
            "Imran Qureshi",
            "Bengaluru",
            8,
            "Two helpers and a small van. Everything is wrapped before it is lifted.",
        ),
        (
            "Santosh Gaikwad",
            "Pune",
            6,
            "Narrow stairs and heavy cupboards are a normal day for us.",
        ),
    ],
    "Water purifier service": [
        (
            "Gita Subramanian",
            "Chennai",
            5,
            "RO and UV purifiers. I test the water in front of you.",
        ),
        ("Naveen Prasad", "Bengaluru", 4, "Filter changes and leaks for all major brands."),
        (
            "Ashwini Joglekar",
            "Pune",
            6,
            "I note down your filter date, so you know when the next one is due.",
        ),
    ],
}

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
    ("Tara Bose", "Bengaluru"),
    ("Kabir Malhotra", "Pune"),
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
    (5, "Fixed in half an hour. I had been putting it off for months."),
    (4, "Good work. Arrived a little late but called ahead."),
    (5, "Very careful with the furniture."),
    (4, "Did what was asked at the price shown."),
    (3, "The job is done, but I had to ask for the mess to be cleared."),
    (5, "Patient with my many questions."),
    (4, ""),
    (5, "My mother was home alone and felt completely at ease."),
    (5, "Told me I did not need the bigger repair. Honest."),
    (4, "Neat finish. Took longer than planned."),
    (2, "Had to come back a second time to finish."),
    (5, ""),
    (5, "Took shoes off at the door without being asked."),
    (4, "Knew the building's old wiring and pipes well."),
    (5, "Third time I have booked. Same good work each time."),
    (5, "Showed me the old part and why it had failed."),
    (3, "Fine work, though communication could be better."),
    (5, "Quick, polite, and left the place cleaner than before."),
    (4, "Fair price and no surprises."),
    (5, "Came prepared, so there was no second trip to the shop."),
    (1, "Did not finish the job and I had to call someone else."),
    (5, "Gave me tips so it does not happen again."),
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
        for name, row in SERVICES.items():
            icon, price, minutes, description, visit, happens, includes, packages = row
            service = Service(
                name=name,
                icon=icon,
                base_price=price,
                duration_minutes=minutes,
                description=description,
                visit_name=visit,
                visit_description=happens,
                includes="\n".join(includes),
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
            working_days="1111111"
            if email
            else self.random.choice(["1111110", "1111111", "1111100"]),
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

    def request(
        self,
        customer,
        service,
        status,
        *,
        professional=None,
        requested,
        visit,
        slot=None,
        paid=True,
    ):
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
            slot=slot or self.random.choice(list(Slot)),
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

        if status == Status.ASSIGNED:
            row.start_code = f"{self.random.randint(0, 9999):04d}"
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
            row.started_at = done - timedelta(minutes=package.duration_minutes if package else 45)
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

    rows = [
        (name, service, *rest)
        for service, people in PROFESSIONALS.items()
        for name, *rest in people
    ]
    professionals = [
        seeder.professional(row, services, DEMO_LOGINS["Professional"] if n == 0 else None)
        for n, row in enumerate(rows)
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
    db.session.flush()
    _add_notifications({p.full_name: p for p in [*professionals, *customers]})
    db.session.commit()


def _add_notifications(people) -> None:
    """A few messages, so the bell has something to show."""
    news = [
        ("Priya Raman", "Lakshmi Anand cannot take", Status.REJECTED),
        ("Priya Raman", "Ravi Menon will come for", Status.ASSIGNED),
        ("Ravi Menon", "Thomas Varghese asked for you:", Status.REQUESTED),
        ("Ravi Menon", "Priya Raman is expecting you today for", Status.ASSIGNED),
    ]
    for name, words, status in news:
        person = people[name]
        about = next(
            r
            for r in person.requests
            if r.status == status and (status != Status.ASSIGNED or r.scheduled_date == today())
        )
        db.session.add(
            Notification(
                user_id=person.user_id, request_id=about.id, message=f"{words} {about.title}"
            )
        )


def _add_requests(seeder, services, professionals, customers) -> None:
    pick = seeder.random
    person = {p.full_name: p for p in [*professionals, *customers]}

    # Eight weeks of finished work across the platform.
    for number in range(100):
        professional = professionals[number % len(professionals)]
        nearby = [c for c in customers if c.city == professional.city]
        requested = -56 + number // 2
        seeder.request(
            pick.choice(nearby),
            professional.service,
            Status.CLOSED,
            professional=professional,
            requested=requested,
            visit=requested + pick.randint(1, 3),
        )

    # A fuller diary for the demo professional.
    regulars = [c for c in customers if c.city == "Chennai"]
    for number in range(11):
        requested = -54 + number * 5
        seeder.request(
            regulars[number % len(regulars)],
            services["Plumbing"],
            Status.CLOSED,
            professional=person["Ravi Menon"],
            requested=requested,
            visit=requested + 2,
        )

    def add(customer, service, status, professional=None, **when):
        seeder.request(
            person[customer],
            services[service],
            status,
            professional=person[professional] if professional else None,
            **when,
        )

    # What the three demo accounts see when they sign in.
    evening, afternoon, morning = Slot.EVENING, Slot.AFTERNOON, Slot.MORNING
    add(
        "Priya Raman",
        "Home cleaning",
        Status.CLOSED,
        "Farida Sheikh",
        requested=-5,
        visit=-2,
        paid=False,
    )
    add(
        "Priya Raman",
        "Plumbing",
        Status.ASSIGNED,
        "Ravi Menon",
        requested=-1,
        visit=0,
        slot=evening,
    )
    add("Priya Raman", "Salon at home", Status.REJECTED, "Lakshmi Anand", requested=-2, visit=2)
    add("Priya Raman", "AC repair", Status.REQUESTED, requested=0, visit=4)
    add("Priya Raman", "Painting", Status.CANCELLED, requested=-12, visit=-8)
    add(
        "Aditya Sen",
        "Plumbing",
        Status.ASSIGNED,
        "Ravi Menon",
        requested=-2,
        visit=0,
        slot=afternoon,
    )
    add(
        "Harish Iyer",
        "Plumbing",
        Status.ASSIGNED,
        "Ravi Menon",
        requested=-2,
        visit=2,
        slot=morning,
    )
    add(
        "Thomas Varghese",
        "Plumbing",
        Status.REQUESTED,
        "Ravi Menon",
        requested=0,
        visit=1,
        slot=morning,
    )
    add("Harish Iyer", "Plumbing", Status.REQUESTED, requested=0, visit=3, slot=afternoon)
    add("Aditya Sen", "Plumbing", Status.REQUESTED, requested=0, visit=5, slot=evening)

    add("Neha Kapoor", "Plumbing", Status.REQUESTED, requested=-1, visit=5)
    add("Neha Kapoor", "Carpentry", Status.ASSIGNED, "Nadeem Akhtar", requested=-3, visit=1)
    add("Aditya Sen", "AC repair", Status.ASSIGNED, "Suresh Pillai", requested=-1, visit=1)
    add(
        "Thomas Varghese",
        "Electrical work",
        Status.REJECTED,
        "Joseph Kurian",
        requested=-6,
        visit=2,
    )
    add("Sana Mirza", "Pest control", Status.REQUESTED, requested=-1, visit=2)
    add("Rohan Desai", "Appliance repair", Status.CANCELLED, requested=-20, visit=-17)
    add("Divya Krishnan", "Gardening", Status.REQUESTED, requested=0, visit=6)
    add("Tara Bose", "Home cleaning", Status.ASSIGNED, "Kavya Shetty", requested=-2, visit=1)
    add(
        "Kabir Malhotra",
        "Electrical work",
        Status.ASSIGNED,
        "Vikram Deshmukh",
        requested=-1,
        visit=2,
    )
