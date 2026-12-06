"""Report layouts, Questions, Your input and Compliance (Louis's office design: renderInput, renderLayouts, renderQuestions,
renderCompliance in IMI website mock-up - DEMO COPY for Department, 6 Nov 2026).

- Your input: FSA's internal notes area. A note (topic, text, files) is stored with who wrote it and when. Notes and their files are
  never changed or deleted (database triggers, migration 0002): the page only adds.
- Compliance and Report layouts: the texts the design shows as fixed content (legal basis, privacy, terms, how figures are worked out,
  the notes taken off each page, the report layouts) are ContentBlocks that head office keeps up to date. Every save keeps who and when
  on the block and writes a history line with the full new text (append-only).
- Questions: Louis's open and answered questions for the build, kept up to date by head office, each with its own history.
"""
import uuid

from django.db import models
from django.utils import timezone

from people.models import Person

# The design's NOTE_TOPICS, word for word (renderInput).
NOTE_TOPICS = ["Reports and deadlines", "Department / DoA", "PEOs and provinces", "Inspectors and structure", "Non-conformance types",
               "Contracts and payment", "Other"]


class Note(models.Model):
    note_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    topic = models.CharField(max_length=64)
    text = models.TextField()
    author = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")   # empty: a made-up seeded note
    author_label = models.CharField(max_length=200)            # the name shown (the person's display name when the note was written)
    created_at = models.DateTimeField(default=timezone.now)
    seed_key = models.CharField(max_length=40, blank=True, default="", db_index=True)   # the seed command's own notes only

    class Meta:
        ordering = ["-created_at"]


class NoteFile(models.Model):
    file_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    note = models.ForeignKey(Note, on_delete=models.PROTECT, related_name="files")
    name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=100, blank=True, default="")
    size = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    content = models.BinaryField(null=True)                    # empty: a name only (the design's made-up example files)
    added_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    added_at = models.DateTimeField(default=timezone.now)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "added_at"]


class ContentBlock(models.Model):
    """One text block the design shows as fixed content. kind: 'list' (items are lines; **bold** marks the design's bold lead),
    'table' (items are rows of [part, today, in the platform]) or 'text' (items are paragraphs)."""
    key = models.CharField(max_length=64, primary_key=True)
    page = models.CharField(max_length=20)                     # 'compliance', 'pagenotes' (Compliance section 5) or 'layouts'
    kind = models.CharField(max_length=10)
    order = models.PositiveSmallIntegerField(default=0)
    tab = models.CharField(max_length=20, blank=True, default="")   # pagenotes only: the tab the notes were taken from
    title = models.CharField(max_length=300)
    note = models.TextField(blank=True, default="")           # a grey note under the title (the terms' "Draft wording ...")
    items = models.JSONField(default=list)
    version = models.PositiveIntegerField(default=1)
    changed_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    changed_by_label = models.CharField(max_length=200)
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["page", "order"]


class ContentBlockHistory(models.Model):
    """Append-only (migration 0002): one line per save, with the full text as saved."""
    block = models.ForeignKey(ContentBlock, on_delete=models.PROTECT, related_name="history")
    version = models.PositiveIntegerField()
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    by_label = models.CharField(max_length=200)
    what = models.TextField()
    title = models.CharField(max_length=300)
    note = models.TextField(blank=True, default="")
    items = models.JSONField(default=list)

    class Meta:
        ordering = ["-at", "-id"]


class Question(models.Model):
    STATUSES = [("open", "Still open"), ("answered", "Answered")]
    question_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=10, choices=STATUSES, default="open")
    order = models.PositiveIntegerField(default=0)             # the place in its own list (open or answered)
    text = models.TextField()                                  # the question as asked
    answer = models.TextField(blank=True, default="")         # the line shown in "Answered"
    created_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_by_label = models.CharField(max_length=200)
    created_at = models.DateTimeField(default=timezone.now)
    changed_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    changed_by_label = models.CharField(max_length=200)
    changed_at = models.DateTimeField(default=timezone.now)
    seed_key = models.CharField(max_length=40, blank=True, default="", db_index=True)

    class Meta:
        ordering = ["status", "order"]


class QuestionHistory(models.Model):
    """Append-only (migration 0002): who did what to a question, and when."""
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="history")
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    by_label = models.CharField(max_length=200)
    what = models.TextField()

    class Meta:
        ordering = ["at", "id"]
