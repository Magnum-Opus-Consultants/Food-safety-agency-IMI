"""The day record's number, made the same way on every phone and on the server (design 03, R19)."""
import uuid

# Fixed for ever: changing it would give every day a new number.
RECORD_NAMESPACE = uuid.UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d")


def record_id(abattoir_id, record_date, shift):
    return uuid.uuid5(RECORD_NAMESPACE, f"{abattoir_id}|{record_date.isoformat() if hasattr(record_date, 'isoformat') else record_date}|{shift}")
