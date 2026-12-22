from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import FileUploadForm


class FileUploadTests(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.settings_override = override_settings(
            ANDROID_MEDIA_ROOT=Path(self.media_dir.name)
        )
        self.settings_override.enable()
        self.user = get_user_model().objects.create_user(
            email="uploader@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)
        self.upload_url = reverse("upload_file")

    def tearDown(self):
        self.settings_override.disable()
        self.media_dir.cleanup()

    def test_upload_form_accepts_multiple_files(self):
        response = self.client.get(self.upload_url)

        self.assertContains(response, 'name="files"')
        self.assertContains(response, "multiple")
        self.assertContains(
            response,
            'accept="image/*,video/*,application/*,text/*,audio/*"',
        )
        self.assertContains(response, 'href="/storage/upload/" class="nav-link active"')
        self.assertContains(response, "Available storage")
        self.assertContains(response, "About Personal Cloud")
        self.assertContains(response, "Choose files to upload")

    def test_file_form_accepts_500_files(self):
        files = [
            SimpleUploadedFile(f"file-{number}.txt", b"content")
            for number in range(500)
        ]

        form = FileUploadForm(files={"files": files})

        self.assertTrue(form.is_valid(), form.errors)

    def test_file_form_rejects_more_than_500_files(self):
        files = [
            SimpleUploadedFile(f"file-{number}.txt", b"content")
            for number in range(501)
        ]

        form = FileUploadForm(files={"files": files})

        self.assertFalse(form.is_valid())
        self.assertIn(
            "You can upload a maximum of 500 files at a time.",
            form.errors["files"],
        )

    def test_dashboard_loads_for_signed_in_user(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)

    def test_upload_form_renders_replace_confirmation_dialog(self):
        response = self.client.get(self.upload_url)

        self.assertContains(response, 'id="replace-dialog"')
        self.assertContains(response, "Files already exist")
        self.assertContains(response, "Delete existing and upload")

    def test_uploads_multiple_files(self):
        response = self.client.post(
            self.upload_url,
            {
                "files": [
                    SimpleUploadedFile("first.txt", b"first file"),
                    SimpleUploadedFile("second.txt", b"second file"),
                ]
            },
        )

        self.assertRedirects(response, reverse("home"))
        self.assertEqual(
            (Path(self.media_dir.name) / "first.txt").read_bytes(),
            b"first file",
        )
        self.assertEqual(
            (Path(self.media_dir.name) / "second.txt").read_bytes(),
            b"second file",
        )

    def test_requires_at_least_one_file(self):
        response = self.client.post(self.upload_url, {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required.")

    def test_rejects_batch_when_a_file_name_already_exists(self):
        (Path(self.media_dir.name) / "existing.txt").write_bytes(b"existing")

        response = self.client.post(
            self.upload_url,
            {
                "files": [
                    SimpleUploadedFile("new.txt", b"new file"),
                    SimpleUploadedFile("existing.txt", b"replacement"),
                ]
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A file with that name already exists.")
        self.assertContains(response, "existing.txt")
        self.assertFalse((Path(self.media_dir.name) / "new.txt").exists())
        self.assertEqual(
            (Path(self.media_dir.name) / "existing.txt").read_bytes(),
            b"existing",
        )

    def test_conflict_confirmation_replaces_existing_file_and_uploads_batch(self):
        existing_path = Path(self.media_dir.name) / "existing.txt"
        existing_path.write_bytes(b"old content")
        upload_files = [
            SimpleUploadedFile("new.txt", b"new file"),
            SimpleUploadedFile("existing.txt", b"replacement"),
        ]

        conflict_response = self.client.post(
            self.upload_url,
            {"files": upload_files},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(conflict_response.status_code, 409)
        conflict_data = conflict_response.json()
        self.assertEqual(conflict_data["conflicts"], ["existing.txt"])
        self.assertEqual(existing_path.read_bytes(), b"old content")
        self.assertFalse((Path(self.media_dir.name) / "new.txt").exists())

        upload_files = [
            SimpleUploadedFile("new.txt", b"new file"),
            SimpleUploadedFile("existing.txt", b"replacement"),
        ]
        upload_response = self.client.post(
            self.upload_url,
            {
                "files": upload_files,
                "replace_confirmation": conflict_data["confirmation_token"],
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(upload_response.status_code, 200)
        self.assertEqual(upload_response.json()["redirect_url"], reverse("home"))
        self.assertEqual(existing_path.read_bytes(), b"replacement")
        self.assertEqual(
            (Path(self.media_dir.name) / "new.txt").read_bytes(),
            b"new file",
        )

    def test_rejects_duplicate_names_within_batch(self):
        response = self.client.post(
            self.upload_url,
            {
                "files": [
                    SimpleUploadedFile("same.txt", b"first"),
                    SimpleUploadedFile("same.txt", b"second"),
                ]
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The selected files contain duplicate file names.")
        self.assertFalse((Path(self.media_dir.name) / "same.txt").exists())
