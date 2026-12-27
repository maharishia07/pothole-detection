"""Who may move a complaint from which status to which."""

SUPER_ADMIN = "super_admin"
AUTHORITY = "municipal_authority"
OFFICER = "department_officer"
MONITOR = "monitoring_user"

MANAGERS = frozenset({SUPER_ADMIN, AUTHORITY})
STAFF = MANAGERS | {OFFICER}

TRANSITIONS: dict[str, dict[str, frozenset[str]]] = {
    "pending": {"verified": MANAGERS, "rejected": MANAGERS, "assigned": MANAGERS},
    "verified": {"assigned": MANAGERS, "rejected": MANAGERS},
    "assigned": {"in_progress": STAFF, "rejected": MANAGERS},
    "in_progress": {"resolved": STAFF, "assigned": MANAGERS},
    "resolved": {"reopened": STAFF},
    "rejected": {"reopened": MANAGERS},
    "reopened": {"assigned": MANAGERS, "in_progress": STAFF, "rejected": MANAGERS},
}


def allowed_transitions(status: str, role: str) -> list[str]:
    return [new for new, roles in TRANSITIONS[status].items() if role in roles]


def transition_error(status: str, new_status: str, role: str, has_department: bool) -> tuple[int, str] | None:
    """None when allowed, otherwise the HTTP status and message."""
    roles = TRANSITIONS[status].get(new_status)
    if roles is None:
        return 409, f"A complaint cannot go from {status} to {new_status}."
    if role not in roles:
        return 403, "Your role cannot make this change."
    if new_status in ("assigned", "in_progress") and not has_department:
        return 409, "Choose a department first."
    return None
