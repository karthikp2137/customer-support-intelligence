"""Synthetic demo tickets for local demos and the analytics dashboard.

EVERYTHING HERE IS INVENTED. The scenarios below were written by hand for this project; they are not real
customer complaints, not drawn from the ML training data, and not evidence of model quality on real tickets.
Seeded rows are marked `source = "demo"` and demo users use the reserved `demo-seed-` email prefix.

Each scenario carries the labels its author intended (category / priority / tone). The seeder uses those as the
simulated *agent decisions*; model *recommendations* come from running the real trained models on the text.
The two are never derived from each other.

This module is pure (no database access) so the generator can be tested deterministically.
"""

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

DEMO_EMAIL_PREFIX = "demo-seed-"
DEMO_EMAIL_DOMAIN = "example.com"

PRIORITY_ORDER = ("low", "medium", "high")

# (first, last): invented names; the "(demo)" suffix is added on creation.
CUSTOMER_NAMES = [
    ("Alex", "Rivera"), ("Priya", "Nair"), ("Jordan", "Lee"), ("Sofia", "Marquez"), ("Daniel", "Okoye"),
    ("Mei", "Tanaka"), ("Lucas", "Brandt"), ("Amara", "Mensah"), ("Noah", "Fischer"), ("Isla", "Murphy"),
    ("Ravi", "Kulkarni"), ("Chloe", "Dubois"), ("Omar", "Haddad"), ("Elena", "Petrova"), ("Samuel", "Adeyemi"),
    ("Hannah", "Larsen"), ("Mateo", "Silva"), ("Aisha", "Rahman"), ("Ethan", "Walsh"), ("Yuki", "Mori"),
    ("Grace", "Owusu"), ("Leo", "Novak"), ("Zara", "Qureshi"), ("Finn", "Andersen"),
]
AGENT_NAMES = [("Sam", "Okafor"), ("Riley", "Chen"), ("Morgan", "Patel")]

PRODUCTS = ["wireless earbuds", "espresso machine", "smart watch", "air purifier", "bluetooth speaker",
            "robot vacuum", "e-reader", "fitness tracker"]
PLANS = ["Basic", "Plus", "Business"]

# Tone wrappers. Intended sentiment = the tone used.
OPENERS = {
    "negative": ["This is really frustrating.", "I'm quite disappointed.", "Honestly this is unacceptable.",
                 "I've had a bad experience so far."],
    "neutral": ["Hello,", "Hi there,", "Good morning,", ""],
    "positive": ["Hi! Love your store so far.", "Hello, thanks for the great service until now.",
                 "Hi team, really happy with my previous orders."],
}
CLOSERS = {
    "negative": ["Please sort this out quickly.", "I expect a proper answer this time.",
                 "I'm considering cancelling my account over this."],
    "neutral": ["Thanks.", "Please let me know.", "Regards."],
    "positive": ["Thanks so much for your help!", "Appreciate it, you've been great.", "Thank you, have a nice day!"],
}
TONE_WEIGHTS = {"negative": 0.45, "neutral": 0.40, "positive": 0.15}


@dataclass(frozen=True)
class Scenario:
    subject: str
    body: str  # may use {order} {product} {plan} {amount} {date}
    priority: str


# Category names match the trained model's label set, so agent decisions and recommendations are comparable.
SCENARIOS: dict[str, list[Scenario]] = {
    "Billing and Payments": [
        Scenario("Charged twice for order {order}", "I was charged twice for order {order}. My card statement shows "
                 "two payments of ${amount} on {date}. Please refund the duplicate charge.", "high"),
        Scenario("Invoice missing VAT number", "The invoice for order {order} does not show our company VAT number. "
                 "Can you reissue the invoice with the correct billing details?", "low"),
        Scenario("Payment declined but money taken", "My payment was declined at checkout but ${amount} was still "
                 "taken from my bank account. I don't know whether the order went through.", "high"),
        Scenario("Question about subscription renewal charge", "I see a renewal charge of ${amount} for the {plan} "
                 "plan. I thought I had switched to monthly billing. Could you check my account?", "medium"),
    ],
    "Customer Service": [
        Scenario("Nobody replied to my previous request", "I contacted you last week about order {order} and haven't "
                 "heard back. Could someone please follow up on it?", "medium"),
        Scenario("Change delivery address on account", "I moved recently and need to update the default delivery "
                 "address on my account. The settings page won't let me save the new address.", "low"),
        Scenario("Complaint about courier behaviour", "The courier left my parcel for order {order} outside in the "
                 "rain and was rude when I asked about it. I'd like to file a complaint.", "medium"),
    ],
    "General Inquiry": [
        Scenario("Do you ship internationally?", "I'd like to order a {product} but live outside the country. Do you "
                 "ship internationally and how long does delivery take?", "low"),
        Scenario("Opening hours for the support line", "What are the opening hours of your phone support line? I'd "
                 "like to call about a general question.", "low"),
        Scenario("Gift wrapping option", "Is it possible to add gift wrapping and a note to an order of a "
                 "{product}? I couldn't find the option at checkout.", "low"),
    ],
    "Human Resources": [
        Scenario("Application status for warehouse role", "I applied for a warehouse associate position three weeks "
                 "ago and haven't heard anything. Could you tell me the status of my application?", "low"),
        Scenario("Verification of employment letter", "I'm a former employee and need a verification of employment "
                 "letter for a mortgage application. Who should I contact?", "medium"),
    ],
    "IT Support": [
        Scenario("Can't log in after password reset", "I reset my password but the login page keeps saying my "
                 "credentials are invalid. I've tried two browsers and cleared my cache.", "high"),
        Scenario("Two-factor code never arrives", "The two-factor authentication code is never delivered to my phone, "
                 "so I'm locked out of my account. My number hasn't changed.", "high"),
        Scenario("Account email change not saving", "I'm trying to change the email address on my account but the "
                 "confirmation link says it has expired every time.", "medium"),
    ],
    "Product Support": [
        Scenario("{product} stopped working after a week", "The {product} from order {order} stopped working after "
                 "only a week of normal use. It no longer turns on even after charging overnight.", "medium"),
        Scenario("How to pair the {product}", "I can't figure out how to pair the {product} with my phone. The manual "
                 "doesn't match what I see in the app.", "low"),
        Scenario("Missing parts in standing desk box", "The standing desk I received in order {order} is missing "
                 "two screws and the assembly instructions. I can't put it together.", "medium"),
        Scenario("Warranty claim for {product}", "My {product} has a manufacturing defect, the casing is cracked. "
                 "It's still under warranty. How do I start a warranty claim?", "medium"),
    ],
    "Returns and Exchanges": [
        Scenario("Wrong size delivered", "I ordered size 42 running shoes in order {order} but received size 39. I'd "
                 "like to exchange them for the correct size.", "medium"),
        Scenario("Refund not received for returned item", "I returned the {product} from order {order} on {date} "
                 "and the tracking shows it was delivered to your warehouse, but I haven't received my refund of "
                 "${amount}.", "high"),
        Scenario("How do I return an unopened item?", "I'd like to return an unopened {product} from order {order}. "
                 "Could you send me a return label?", "low"),
        Scenario("Item arrived damaged", "The {product} in order {order} arrived with a broken part and the box was "
                 "crushed. I want a replacement or a refund.", "high"),
    ],
    "Sales and Pre-Sales": [
        Scenario("Bulk order discount", "Our office would like to order 40 units of the {product}. Do you offer a "
                 "volume discount or business pricing?", "medium"),
        Scenario("Upgrade to the {plan} plan", "We're considering upgrading to the {plan} plan. What exactly is "
                 "included and can we try it before committing?", "low"),
        Scenario("Is the {product} back in stock soon?", "The {product} has been out of stock for weeks. Do you know "
                 "when it will be available again? I'd like to pre-order.", "low"),
    ],
    "Service Outages and Maintenance": [
        Scenario("Website down during checkout", "Your website shows an error page every time I try to check out. "
                 "It has been down for at least an hour and I can't place my order.", "high"),
        Scenario("Order tracking page not loading", "The order tracking page has not loaded for me since this "
                 "morning. It just spins forever. Is there a known outage?", "medium"),
        Scenario("Scheduled maintenance question", "I received an email about scheduled maintenance on {date}. Will "
                 "I still be able to access my orders during that window?", "low"),
    ],
    "Technical Support": [
        Scenario("Mobile app crashes on startup", "Since the latest update the mobile app crashes immediately when I "
                 "open it. I've reinstalled it and restarted my phone, same problem.", "high"),
        Scenario("Discount code error at checkout", "The checkout shows 'something went wrong' when I apply a valid "
                 "discount code. Without the code the order goes through.", "medium"),
        Scenario("Notifications not working in app", "I no longer receive push notifications about my deliveries "
                 "even though notifications are enabled in my phone settings.", "low"),
    ],
}
CATEGORY_WEIGHTS = {
    "Billing and Payments": 13, "Customer Service": 9, "General Inquiry": 7, "Human Resources": 2,
    "IT Support": 9, "Product Support": 14, "Returns and Exchanges": 16, "Sales and Pre-Sales": 7,
    "Service Outages and Maintenance": 8, "Technical Support": 15,
}

RESOLUTIONS = {
    "Billing and Payments": "Duplicate charge confirmed and refunded; customer notified of the 3-5 day bank delay.",
    "Customer Service": "Followed up with the customer and updated the account as requested.",
    "General Inquiry": "Answered the question and linked the relevant help-centre article.",
    "Human Resources": "Forwarded to the HR team, who replied to the customer directly.",
    "IT Support": "Reset the login session and two-factor settings; customer confirmed access restored.",
    "Product Support": "Troubleshooting steps sent; replacement shipped where the product was faulty.",
    "Returns and Exchanges": "Return label issued and refund/exchange processed after the item was received.",
    "Sales and Pre-Sales": "Shared pricing and plan details; handed over to the sales team.",
    "Service Outages and Maintenance": "Incident resolved by the platform team; customer informed.",
    "Technical Support": "Issue reproduced and fixed in the latest release; customer confirmed it works.",
}

# Median hours to resolution by (agent-decided) priority; log-normal spread.
RESOLVE_MEDIAN_HOURS = {"high": 6.0, "medium": 22.0, "low": 54.0}
REVIEW_MEDIAN_HOURS = {"high": 1.0, "medium": 5.0, "low": 16.0}
STALE_SHARE = 0.10  # never triaged, whatever their age
STUCK_SHARE = 0.15  # waiting on a third party etc.: resolution takes many times longer


@dataclass
class DemoComment:
    at: datetime
    author: str  # "agent" | "customer"
    body: str
    is_internal: bool = False


@dataclass
class DemoTicket:
    customer_index: int
    subject: str
    description: str
    created_at: datetime
    # Labels the scenario author intended. Used ONLY as simulated agent decisions, never as model output.
    intended_category: str
    intended_priority: str
    intended_sentiment: str
    status: str
    reviewed_at: datetime | None = None
    reviewer_index: int | None = None
    assignee_index: int | None = None
    decides_sentiment: bool = False
    resolved_at: datetime | None = None
    resolution: str | None = None
    comments: list[DemoComment] = field(default_factory=list)

    @property
    def reviewed(self) -> bool:
        return self.reviewed_at is not None

    def final_values(self) -> dict[str, str | None]:
        """Simulated agent decisions; all None while unreviewed (the same rule real tickets follow)."""
        if not self.reviewed:
            return {"category": None, "priority": None, "sentiment": None}
        return {
            "category": self.intended_category,
            "priority": self.intended_priority,
            "sentiment": self.intended_sentiment if self.decides_sentiment else None,
        }


def demo_email(kind: str, index: int) -> str:
    return f"{DEMO_EMAIL_PREFIX}{kind}-{index + 1:02d}@{DEMO_EMAIL_DOMAIN}"


def customer_name(index: int) -> str:
    first, last = CUSTOMER_NAMES[index]
    return f"{first} {last} (demo)"


def agent_name(index: int) -> str:
    first, last = AGENT_NAMES[index]
    return f"{first} {last} (demo agent)"


def _lognormal_hours(rng: random.Random, median: float, sigma: float = 0.7) -> float:
    return median * math.exp(rng.gauss(0.0, sigma))


def _pick(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys])[0]


def _slots(rng: random.Random, now: datetime) -> dict[str, str]:
    """One set of values per ticket, so subject and body mention the same order/product."""
    return dict(
        order=f"#A{rng.randint(10000, 99999)}",
        product=rng.choice(PRODUCTS),
        plan=rng.choice(PLANS),
        amount=f"{rng.randint(12, 480)}.{rng.randint(0, 99):02d}",
        date=(now - timedelta(days=rng.randint(2, 20))).strftime("%d %B"),
    )


def _created_at(rng: random.Random, now: datetime, days: int) -> datetime:
    # Weekdays busier than weekends; mild growth towards recent days. Hours 07:00-22:59.
    while True:
        back = rng.randrange(days)
        day = (now - timedelta(days=back)).date()
        weight = (0.5 if day.weekday() >= 5 else 1.0) * (1.0 - 0.6 * back / days)
        if rng.random() < weight:
            break
    created = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo) + timedelta(
        hours=rng.randint(7, 22), minutes=rng.randint(0, 59), seconds=rng.randint(0, 59)
    )
    return min(created, now - timedelta(minutes=rng.randint(5, 90)))


def generate(count: int = 150, seed: int = 42, now: datetime | None = None, days: int = 60) -> list[DemoTicket]:
    """Deterministic for a given (count, seed, now, days). `now` must be timezone-aware."""
    if now is None or now.tzinfo is None:
        raise ValueError("generate() needs a timezone-aware `now`")
    rng = random.Random(seed)
    tickets: list[DemoTicket] = []
    for _ in range(count):
        category = _pick(rng, CATEGORY_WEIGHTS)
        sc = rng.choice(SCENARIOS[category])
        tone = _pick(rng, TONE_WEIGHTS)
        priority = sc.priority
        if rng.random() < 0.15:  # same issue, different urgency for this customer
            i = PRIORITY_ORDER.index(priority) + rng.choice((-1, 1))
            priority = PRIORITY_ORDER[min(max(i, 0), 2)]

        slots = _slots(rng, now)
        body = sc.body.format(**slots)
        opener, closer = rng.choice(OPENERS[tone]), rng.choice(CLOSERS[tone])
        if priority == "high" and rng.random() < 0.5:
            closer = "This is urgent. " + closer
        description = " ".join(p for p in (opener, body, closer) if p)
        created = _created_at(rng, now, days)
        t = DemoTicket(
            customer_index=rng.randrange(len(CUSTOMER_NAMES)),
            subject=sc.subject.format(**slots)[:200],
            description=description,
            created_at=created,
            intended_category=category,
            intended_priority=priority,
            intended_sentiment=tone,
            status="open",
        )

        review_at = created + timedelta(hours=_lognormal_hours(rng, REVIEW_MEDIAN_HOURS[priority], 0.9))
        stale = rng.random() < STALE_SHARE
        if review_at < now and not stale:
            agent = rng.randrange(len(AGENT_NAMES))
            t.reviewed_at, t.reviewer_index, t.assignee_index = review_at, agent, agent
            t.decides_sentiment = rng.random() < 0.7  # sentiment is optional/experimental for agents
            t.comments.append(DemoComment(review_at + timedelta(minutes=rng.randint(2, 30)), "agent",
                                          "Thanks for getting in touch. I'm looking into this now and will update "
                                          "you here."))
            if rng.random() < 0.25:
                t.comments.append(DemoComment(review_at + timedelta(minutes=rng.randint(1, 10)), "agent",
                                              "Checked order history; no previous tickets on this issue.", True))

            resolve_h = _lognormal_hours(rng, RESOLVE_MEDIAN_HOURS[priority])
            if rng.random() < STUCK_SHARE:
                resolve_h *= rng.uniform(8, 30)
            resolve_at = created + timedelta(hours=max(resolve_h,
                                                       (review_at - created).total_seconds() / 3600 + 0.25))
            if resolve_at < now:
                t.resolved_at = resolve_at
                t.resolution = RESOLUTIONS[category]
                t.status = "closed" if (now - resolve_at) > timedelta(days=7) and rng.random() < 0.6 else "resolved"
                t.comments.append(DemoComment(resolve_at, "agent", f"Update: {RESOLUTIONS[category]} Marking this "
                                              "ticket as resolved; reply here if anything else comes up."))
                if tone != "negative" and rng.random() < 0.3:
                    t.comments.append(DemoComment(resolve_at + timedelta(hours=1), "customer",
                                                  "Thanks, that solved it."))
            else:
                t.status = "in_progress" if rng.random() < 0.75 else "open"
                if tone == "negative" and rng.random() < 0.4:
                    t.comments.append(DemoComment(min(now, review_at + timedelta(hours=8)), "customer",
                                                  "Any update on this? It's been a while."))
        t.comments.sort(key=lambda c: c.at)
        t.comments = [c for c in t.comments if c.at <= now]
        tickets.append(t)
    tickets.sort(key=lambda x: x.created_at)
    return tickets
