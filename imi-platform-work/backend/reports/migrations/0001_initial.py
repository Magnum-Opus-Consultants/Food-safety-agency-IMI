"""Reporting (Louis Visagie, 28 Nov 2026): the daily totals the reports read, the refresh job's state and the background report jobs.
Derived data only: not chained, not append-only, rebuilt from the ledger at any time (manage.py report_rebuild)."""
import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [("people", "0118_database_kind_rules")]

    operations = [
        migrations.CreateModel(
            name="RefreshState",
            fields=[
                ("id", models.SmallIntegerField(default=1, primary_key=True, serialize=False)),
                ("last_event_id", models.BigIntegerField(default=0)),
                ("last_run_started_at", models.DateTimeField(null=True)),
                ("last_run_at", models.DateTimeField(null=True)),
                ("newest_event_at", models.DateTimeField(null=True)),
                ("last_rebuild_at", models.DateTimeField(null=True)),
                ("pending_days", models.IntegerField(default=0)),
                ("lists_hash", models.CharField(blank=True, default="", max_length=64)),
            ],
        ),
        migrations.CreateModel(
            name="DayFact",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField()),
                ("finding", models.CharField(max_length=80)),
                ("species", models.CharField(blank=True, default="", max_length=40)),
                ("measure", models.CharField(max_length=24)),
                ("value", models.BigIntegerField()),
                ("abattoir", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.abattoir")),
            ],
            options={
                "indexes": [models.Index(fields=["finding", "day"], name="report_fact_finding_day")],
                "constraints": [models.UniqueConstraint(fields=("abattoir", "day", "finding", "species", "measure"), name="report_fact_once")],
            },
        ),
        migrations.CreateModel(
            name="DayReported",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField()),
                ("source", models.CharField(max_length=24)),
                ("abattoir", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.abattoir")),
            ],
            options={
                "indexes": [models.Index(fields=["source", "day"], name="report_reported_source_day")],
                "constraints": [models.UniqueConstraint(fields=("abattoir", "day", "source"), name="report_reported_once")],
            },
        ),
        migrations.CreateModel(
            name="DayStatus",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField()),
                ("seqs", models.JSONField(default=dict)),
                ("refreshed_at", models.DateTimeField()),
                ("abattoir", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.abattoir")),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("abattoir", "day"), name="report_status_once")],
            },
        ),
        migrations.CreateModel(
            name="ReportJob",
            fields=[
                ("job_id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ("params", models.JSONField()),
                ("fmt", models.CharField(max_length=8)),
                ("status", models.CharField(default="queued", max_length=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("started_at", models.DateTimeField(null=True)),
                ("finished_at", models.DateTimeField(null=True)),
                ("filename", models.CharField(blank=True, default="", max_length=200)),
                ("content", models.BinaryField(null=True)),
                ("result", models.JSONField(null=True)),
                ("error", models.TextField(blank=True, default="")),
                ("person", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.person")),
            ],
            options={
                "indexes": [models.Index(fields=["status", "created_at"], name="report_job_queue")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("status__in", ["queued", "running", "done", "failed"])), name="report_job_status"),
                    models.CheckConstraint(condition=models.Q(("fmt__in", ["json", "pdf", "xlsx", "docx"])), name="report_job_fmt"),
                ],
            },
        ),
    ]
