"""The settings loader: loopback only, never port 5432 (Meat Factor X), no secret without a value."""
import os
import tempfile

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from imi.envconfig import load_settings_values

GOOD = {
    "IMI_DB_HOST": "127.0.0.1", "IMI_DB_PORT": "5434", "IMI_DB_NAME": "imi_dev", "IMI_DB_USER": "imi_dev",
    "IMI_DB_PASSWORD": "x", "IMI_SECRET_KEY": "k" * 50, "IMI_HTTP_HOST": "127.0.0.1", "IMI_HTTP_PORT": "3470",
}


class ConfigTests(SimpleTestCase):
    def test_good_settings_load(self):
        v = load_settings_values(dict(GOOD))
        self.assertEqual(v["db"]["PORT"], 5434)
        self.assertEqual(v["db"]["HOST"], "127.0.0.1")

    def test_missing_setting_is_refused(self):
        for key in GOOD:
            if key == "IMI_HTTP_HOST":
                continue  # optional: defaults to 127.0.0.1
            env = dict(GOOD)
            del env[key]
            with self.assertRaises(ImproperlyConfigured, msg=key):
                load_settings_values(env)

    def test_database_must_be_on_this_machine(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_values({**GOOD, "IMI_DB_HOST": "10.0.0.5"})

    def test_port_5432_is_refused(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "5432"):
            load_settings_values({**GOOD, "IMI_DB_PORT": "5432"})

    def test_bad_port_is_refused(self):
        for bad in ("abc", "0", "70000", "-1", "54 34"):
            with self.assertRaises(ImproperlyConfigured, msg=bad):
                load_settings_values({**GOOD, "IMI_DB_PORT": bad})

    def test_web_address_must_be_this_machine(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_values({**GOOD, "IMI_HTTP_HOST": "0.0.0.0"})

    def test_short_secret_key_is_refused(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_values({**GOOD, "IMI_SECRET_KEY": "short"})

    def test_password_never_shows_when_printed(self):
        v = load_settings_values({**GOOD, "IMI_DB_PASSWORD": "hunter2-secret"})
        self.assertNotIn("hunter2-secret", repr(v))
        self.assertNotIn("hunter2-secret", str(v))
        self.assertEqual(v["db"]["PASSWORD"], "hunter2-secret")  # still usable

    def test_env_file_parser_reads_keys_and_ignores_comments(self):
        from imi.envconfig import read_env_file
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
            f.write("# comment\nA=1\n\nB=two words\nC=\n")
        try:
            self.assertEqual(read_env_file(f.name), {"A": "1", "B": "two words", "C": ""})
        finally:
            os.unlink(f.name)
