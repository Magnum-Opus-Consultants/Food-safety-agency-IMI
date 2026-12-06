"""Routes under /api/v1/office/ (officecontent). Every view declares required_permission (core.access). No route takes a value in its
path (ids go in the query or the body)."""
from django.urls import path

from .views import (ComplianceView, LayoutsView, NoteAddView, NoteFileView, NotesView, QuestionSaveView, QuestionsView,
                    TextSaveView)

urlpatterns = [
    path("officecontent/notes", NotesView.as_view(), name="officecontent-notes"),
    path("officecontent/notes/add", NoteAddView.as_view(), name="officecontent-notes-add"),
    path("officecontent/notes/file", NoteFileView.as_view(), name="officecontent-notes-file"),
    path("officecontent/compliance", ComplianceView.as_view(), name="officecontent-compliance"),
    path("officecontent/layouts", LayoutsView.as_view(), name="officecontent-layouts"),
    path("officecontent/questions", QuestionsView.as_view(), name="officecontent-questions"),
    path("officecontent/questions/save", QuestionSaveView.as_view(), name="officecontent-questions-save"),
    path("officecontent/texts/save", TextSaveView.as_view(), name="officecontent-texts-save"),
]
