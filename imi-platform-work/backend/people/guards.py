"""No real data in development (design 2.2): every abattoir and person row must be marked invented."""
from .models import Abattoir, Person


class NotInventedError(RuntimeError):
    pass


def assert_all_invented():
    real_ab = Abattoir.objects.filter(is_invented=False).count()
    real_p = Person.objects.filter(is_invented=False).count()
    if real_ab or real_p:
        raise NotInventedError(f"refusing: {real_ab} abattoir row(s) and {real_p} person row(s) are not marked invented. "
                               "Development runs on invented data only.")
