from typing import Any
from .models import RequirementsDraft, ApiDesign

SAMPLES = {
    "rental": {
        "title": "Bicycle rental",
        "brief": "I run a bicycle rental shop. Customers reserve bicycles for a time slot. We need to prevent overlapping bookings, allow cancellations until two hours before pickup, and track returns.",
    },
    "appointments": {
        "title": "Appointment booking",
        "brief": "Our studio needs appointment booking. Customers choose a service and a time slot. Staff should list appointments, prevent double bookings, and cancel an appointment when requested.",
    },
    "inventory": {
        "title": "Equipment inventory",
        "brief": "Our community workshop lends equipment. Staff need to list equipment, register loans to members, record returns, and prevent lending an item that is already checked out.",
    },
}


def sample_draft(key):
    s = SAMPLES[key]
    noun = {"rental": "reservation", "appointments": "appointment", "inventory": "loan"}[key]
    actions = {
        "rental": ["List reservations", "Create a reservation", "Cancel a reservation", "Record a return"],
        "appointments": ["List appointments", "Book an appointment", "Cancel an appointment"],
        "inventory": ["List equipment loans", "Register an equipment loan", "Record a return"],
    }[key]
    reqs = [
        dict(
            id=f"R{i + 1}",
            kind="operation",
            description=a,
            source=s["brief"],
            scenarios=[f"{a} with valid data succeeds"],
        )
        for i, a in enumerate(actions)
    ]
    rule = s["brief"].split(". ")[-1].rstrip(".")
    reqs.append(
        dict(
            id=f"R{len(reqs) + 1}",
            kind="rule",
            description=rule,
            source=s["brief"],
            scenarios=["A conflicting request is documented with a 409 example"],
        )
    )
    return RequirementsDraft.model_validate(
        dict(
            title=s["title"],
            summary=s["brief"],
            requirements=reqs,
            questions=[
                dict(
                    id="Q1",
                    question=f"Who is allowed to create or change a {noun}? Describe the access policy.",
                    blocking=True,
                )
            ],
            assumptions=[
                dict(
                    id="A1",
                    description="Use UTC timestamps and opaque string identifiers; authentication is documented but not implemented.",
                    status="pending",
                )
            ],
        )
    )


def sample_design(key, draft):
    if any(a.status == "rejected" for a in draft.assumptions):
        raise ValueError(
            "This recorded sample cannot redesign rejected conventions. Accept the sample convention or use Gemini to explore a different design."
        )
    name = {"rental": "Reservation", "appointments": "Appointment", "inventory": "Loan"}[key]
    path = {"rental": "reservations", "appointments": "appointments", "inventory": "loans"}[key]
    fields = [
        dict(name="id", type="string", description="Opaque identifier", required=True, example="demo-001"),
        dict(
            name="customer_id",
            type="string",
            description="Customer or member identifier",
            required=True,
            example="customer-001",
        ),
        dict(
            name="resource_id",
            type="string",
            description="Bicycle, service or equipment identifier",
            required=True,
            example="resource-001",
        ),
        dict(
            name="starts_at",
            type="string",
            description="UTC start timestamp",
            required=True,
            example="2026-12-01T10:00:00Z",
        ),
        dict(name="status", type="string", description="Current lifecycle status", required=True, example="confirmed"),
    ]
    rule_text = "; ".join(r.description for r in draft.requirements if r.kind == "rule")
    answers = "; ".join(q.answer for q in draft.questions if q.answer)
    operations = []
    for r in draft.requirements:
        if r.kind != "operation":
            continue
        text = r.description.lower()
        method = (
            "get"
            if text.startswith("list")
            else "post"
            if any(w in text for w in ["create", "book", "register"])
            else "patch"
        )
        operations.append(
            dict(
                method=method,
                path=f"/{path}" + ("/{id}" if method == "patch" else ""),
                summary=r.description,
                description=f"{r.description}. Confirmed business rules: {rule_text}. Access: {answers}. Cross-record rules are documented only in this stateless mock.",
                entity=name,
                requirement_ids=[r.id] + [x.id for x in draft.requirements if x.kind == "rule"],
                request_fields=[]
                if method == "get"
                else ["status"]
                if method == "patch"
                else ["customer_id", "resource_id", "starts_at"],
                success_status=201 if method == "post" else 200,
            )
        )
    # A single PATCH documents lifecycle transitions; never emit duplicate method/path pairs.
    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for op in operations:
        k = (op["method"], op["path"])
        if k in unique:
            old = unique[k]
            old["summary"] += " / " + op["summary"]
            old["description"] += "\n" + op["description"]
            old["requirement_ids"] = list(dict.fromkeys(old["requirement_ids"] + op["requirement_ids"]))
        else:
            unique[k] = op
    return ApiDesign.model_validate(
        dict(
            title=draft.title,
            description=draft.summary,
            entities=[dict(name=name, fields=fields)],
            operations=list(unique.values()),
        )
    )
