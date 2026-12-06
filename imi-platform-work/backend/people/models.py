"""Item 2: who and where (design 03, section 3 part A). Changed by migrations or admin tools, never by a phone.

No ID numbers, cell numbers, birth dates, pay or private e-mail addresses exist here (design section 6).
Passwords live only as Django's own salted hash on the linked auth user (note 04: PBKDF2).
"""
import uuid

from django.conf import settings
from django.db import models, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

SPECIES_GROUPS = [("red_meat", "Red meat"), ("poultry", "Poultry")]
SCOPE_TYPES = [("abattoir", "Abattoir"), ("province", "Province"), ("national", "National")]


class Abattoir(models.Model):
    abattoir_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=200)
    species_group = models.CharField(max_length=16, choices=SPECIES_GROUPS)
    province = models.CharField(max_length=100)
    tier = models.CharField(max_length=16)
    chiller_count = models.PositiveSmallIntegerField(default=2)
    is_invented = models.BooleanField(default=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(chiller_count__gte=1, chiller_count__lte=20), name="abattoir_chiller_count_1_20"),
            models.CheckConstraint(condition=Q(species_group__in=["red_meat", "poultry"]), name="abattoir_species_group"),
        ]

    def __str__(self):
        return self.code


class SlaughterLine(models.Model):
    line_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="lines")
    name = models.CharField(max_length=100)
    species = models.JSONField(default=list)  # list of species names on this line
    # Production (spec 29 Nov 2026): the line's number at its abattoir, 1-based, the set-up order. A Production entry names its line by
    # this number, so it never changes once given (people/0119 numbered the existing lines by name). A new line takes the next number.
    line_no = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["abattoir", "name"], name="line_unique_name_per_abattoir"),
                       models.UniqueConstraint(fields=["abattoir", "line_no"], name="line_unique_no_per_abattoir"),
                       models.CheckConstraint(condition=Q(line_no__gte=1), name="line_no_from_1")]

    def save(self, *args, **kwargs):
        if not self.line_no:
            top = SlaughterLine.objects.filter(abattoir_id=self.abattoir_id).aggregate(m=models.Max("line_no"))["m"]
            self.line_no = (top or 0) + 1
        super().save(*args, **kwargs)


class AppRole(models.Model):
    role_code = models.CharField(max_length=32, primary_key=True)
    label = models.CharField(max_length=100)


class RolePermission(models.Model):
    """One row per allowance. No row = not allowed (design section 6)."""
    role = models.ForeignKey(AppRole, on_delete=models.PROTECT, related_name="permissions")
    permission = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="role_permission_unique")]


class Person(models.Model):
    person_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="person")
    login_name = models.CharField(max_length=150)
    display_name = models.CharField(max_length=200)
    is_invented = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    # Addendum 08 4.1: a vet who is NOT a user is still listed by head office (so the inspector picks the name from one controlled
    # list), with has_login false: such a person can never sign in and holds no permission anywhere.
    has_login = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(Lower("login_name"), name="person_login_name_unique_ci")]

    def __str__(self):
        return self.display_name

    @classmethod
    def create_with_user(cls, login_name, display_name, password, is_invented=True, has_login=True):
        """Make the auth user (which holds only the password hash) and the person together.
        password=None gives an unusable password (the person cannot sign in until one is set)."""
        from django.contrib.auth import get_user_model
        User = get_user_model()
        with transaction.atomic():
            u = User(username=login_name.lower())
            if password is None:
                u.set_unusable_password()
            else:
                u.set_password(password)
            u.save()
            return cls.objects.create(user=u, login_name=login_name, display_name=display_name, is_invented=is_invented, has_login=has_login)


class Assignment(models.Model):
    """One person may hold several roles (Louis: 'or me, the regional manager')."""
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="assignments")
    role = models.ForeignKey(AppRole, on_delete=models.PROTECT)
    scope_type = models.CharField(max_length=16, choices=SCOPE_TYPES)
    scope_value = models.CharField(max_length=100, blank=True, default="")  # abattoir code, province name, or "" for national
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(scope_type__in=["abattoir", "province", "national"]), name="assignment_scope_type"),
            models.CheckConstraint(condition=Q(valid_to__isnull=True) | Q(valid_from__isnull=True) | Q(valid_to__gte=models.F("valid_from")),
                                   name="assignment_valid_range"),
            # Addendum 08 4.1 (R27): a veterinarian is assigned per ABATTOIR only; a province-wide or national vet is refused.
            models.CheckConstraint(condition=~Q(role_id="veterinarian") | Q(scope_type="abattoir"), name="assignment_vet_abattoir_only"),
        ]


class Device(models.Model):
    device_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="devices")
    label = models.CharField(max_length=100, blank=True, default="")
    token_hash = models.CharField(max_length=64, unique=True)   # SHA-256 hex of the device token; the token itself is never stored
    registered_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)


class LoginSession(models.Model):
    session_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="sessions")
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.PROTECT)
    token_hash = models.CharField(max_length=64, unique=True)   # SHA-256 hex; a copy of the database holds no usable token
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)


class LoginAttempt(models.Model):
    """Every sign-in try, for the slow-down rule (5 wrong tries in 15 minutes per login name, 20 per caller address). No password is
    ever stored here. A login name that looks like an ID number is stored only as a keyed fingerprint (people.ids.attempt_key)."""
    login_name = models.CharField(max_length=150, db_index=True)
    ok = models.BooleanField()
    at = models.DateTimeField(default=timezone.now)
    source = models.GenericIPAddressField(null=True, blank=True, db_index=True)    # S1: the caller's address (people.auth.client_address)


class SiteItemSetting(models.Model):
    """Form v2 (addendum 08 3.2, R20; Louis Q2): an abattoir's number of required readings for one form item (sterilizers, hand-wash
    basins). Set only by a person holding site.settings.write for that abattoir (database), 1 to 40, with a reason. Never overwritten
    (append-only): of the lines whose valid_from has come, the one SET LAST counts (B7, Louis 16 Nov 2026). A day copies the numbers when it is opened."""
    setting_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    abattoir = models.ForeignKey(Abattoir, on_delete=models.PROTECT, related_name="item_settings")
    form_code = models.CharField(max_length=32)
    item_key = models.CharField(max_length=64)
    required_readings = models.PositiveSmallIntegerField()
    set_by = models.ForeignKey(Person, on_delete=models.PROTECT)
    set_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField()
    valid_from = models.DateField()
    # Louis, 14 Nov 2026: the number follows the facility's OWN internal controls (its quality management system); FSA conforms to them.
    # So every line names its source: the facility's own document reference (for example its procedure number and version). Required
    # for every new line (program and database, people/0008); lines made before 0008 keep an empty source (shown as "not recorded").
    source_document = models.CharField(max_length=300, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(required_readings__gte=1, required_readings__lte=40), name="site_setting_1_to_40"),
        ]


class AccountEvent(models.Model):
    """Real sign-in S2 (design 2.9): the account history. One line per account change, written BY THE DATABASE (triggers on
    people_person, people_assignment, people_device, auth_user and the set-up codes; people/0114 and later), so a change made outside the
    program (a shell, plain SQL) is recorded too: it then says "no actor given: changed outside the program". Append-only (no UPDATE,
    DELETE or TRUNCATE) with its own hash chain, checked by imi_verify_account_chain(). Never holds a password, a code, a pass or a full
    ID number (a login name is shown as people.ids.mask_login does). Never written by the program directly."""
    event_no = models.BigIntegerField(primary_key=True)                 # gap-free, given by the database
    at = models.DateTimeField()                                          # the database's own clock
    actor_id = models.UUIDField(null=True, blank=True)                  # the person who acted (empty: a server command or outside)
    actor_note = models.TextField(default="")                           # the operator's typed name, or "no actor given: ..."
    subject_id = models.UUIDField(null=True, blank=True, db_index=True)  # the person acted on
    kind = models.CharField(max_length=40)
    detail = models.JSONField(default=dict)
    reason = models.TextField(default="")
    prev_hash = models.BinaryField()
    row_hash = models.BinaryField()

    class Meta:
        ordering = ["event_no"]



class SetupCode(models.Model):
    """Real sign-in S3 (design 2.5; Louis 19 Nov 2026): a ONE-TIME CODE a manager gives a person by phone or face to face, for the first
    password and every forgotten one. 8 characters, shown once, works once, 24 hours, stored only as a PBKDF2 hash. Using it sets the
    person's own password and cancels all his phones and sessions. A new code cancels the earlier one. Never e-mailed.
    Database rules (people/0116): never deleted; only used_at or cancelled_at may be set, once; nobody gives himself a code."""
    code_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="setup_codes")
    code_hash = models.CharField(max_length=200)
    issued_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")   # empty: the server command
    issued_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["person"], condition=Q(used_at__isnull=True, cancelled_at__isnull=True),
                                    name="setup_code_one_live_per_person"),
            models.CheckConstraint(condition=~Q(issued_by=models.F("person")), name="setup_code_not_for_oneself"),
            models.CheckConstraint(condition=Q(used_at__isnull=True) | Q(cancelled_at__isnull=True), name="setup_code_used_or_cancelled"),
        ]


class DatabaseKind(models.Model):
    """Real sign-in S5 (design 2.11): what this database holds, set ONCE and never changed: 'invented' (made-up people and abattoirs
    only: development, the practice copy, the tests) or 'real' (the pilot, production, and the rehearsal with real names).
    The database itself refuses a row of the other kind (people/0118), and a database with no mark takes no person or abattoir at all.
    The program refuses to start when its own setting (IMI_ENV, IMI_DB_KIND) says the other kind (people.dbkind)."""
    id = models.SmallIntegerField(primary_key=True, default=1)
    kind = models.CharField(max_length=16)
    set_at = models.DateTimeField(default=timezone.now)
    set_by = models.TextField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="database_kind_one_row"),
            models.CheckConstraint(condition=Q(kind__in=["invented", "real"]), name="database_kind_values"),
        ]
