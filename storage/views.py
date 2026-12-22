
from pathlib import Path
from datetime import datetime
import os
import shutil
import tempfile

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.signing import BadSignature, SignatureExpired
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from django.urls import reverse
from .forms import FileUploadForm


def get_cloud_files():
    folder = Path(settings.ANDROID_MEDIA_ROOT)
    folder.mkdir(parents=True, exist_ok=True)

    files = []

    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if (
            path.is_file() and not path.name.startswith(".") and path.suffix.lower() in {
            ".jpg", ".jpeg", ".png", ".webp", ".gif"
            }
        ):
            stat = path.stat()
            files.append({
                "name": path.name,
                "file_size": stat.st_size,
                "uploaded_at": datetime.fromtimestamp(stat.st_mtime),
                "url": reverse("cloud_file", kwargs={"filename": path.name}),
            })

    return files


def _upload_context(form):
    storage_dir = Path(settings.ANDROID_MEDIA_ROOT)
    storage_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(storage_dir)

    return {
        "form": form,
        "available_storage_bytes": usage.free,
        "storage_used_percent": (
            round(usage.used / usage.total * 100) if usage.total else 0
        ),
    }


@login_required
def upload_file(request):
    if request.method == "POST":
        is_async_upload = (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
        )
        form = FileUploadForm(request.POST, request.FILES)

        if form.is_valid():
            folder = Path(settings.ANDROID_MEDIA_ROOT)
            folder.mkdir(parents=True, exist_ok=True)

            uploads = [
                (uploaded, folder / Path(uploaded.name.replace("\\", "/")).name)
                for uploaded in form.cleaned_data["files"]
            ]
            names = [destination.name for _, destination in uploads]

            if len(names) != len(set(names)):
                message = "The selected files contain duplicate file names."
                if is_async_upload:
                    return JsonResponse({"error": message}, status=400)
                form.add_error("files", message)
                return render(
                    request,
                    "storage/upload.html",
                    _upload_context(form),
                )

            existing_names = sorted(
                destination.name
                for _, destination in uploads
                if destination.exists()
            )
            confirmation = request.POST.get("replace_confirmation")

            if existing_names and not confirmation:
                token = signing.dumps(
                    {
                        "user_id": request.user.pk,
                        "names": existing_names,
                    },
                    salt="storage.upload_replace",
                )
                if is_async_upload:
                    return JsonResponse(
                        {
                            "conflicts": existing_names,
                            "confirmation_token": token,
                        },
                        status=409,
                    )
                form.add_error(
                    "files",
                    "A file with that name already exists. Conflicting file(s): "
                    + ", ".join(existing_names),
                )
                return render(
                    request,
                    "storage/upload.html",
                    _upload_context(form),
                )

            approved_names = set()
            if confirmation:
                try:
                    approved = signing.loads(
                        confirmation,
                        salt="storage.upload_replace",
                        max_age=600,
                    )
                except (BadSignature, SignatureExpired):
                    message = "The confirmation expired. Please select your files again."
                    if is_async_upload:
                        return JsonResponse({"error": message}, status=400)
                    form.add_error("files", message)
                    return render(
                        request,
                        "storage/upload.html",
                        _upload_context(form),
                    )

                if (
                    approved.get("user_id") != request.user.pk
                    or not set(existing_names).issubset(approved.get("names", []))
                ):
                    if is_async_upload:
                        return JsonResponse(
                            {
                                "error": (
                                    "The files changed while confirming. "
                                    "Please try uploading again."
                                )
                            },
                            status=409,
                        )
                    form.add_error(
                        "files",
                        "The files changed while confirming. Please try uploading again.",
                    )
                    return render(
                        request,
                        "storage/upload.html",
                        _upload_context(form),
                    )

                approved_names = set(approved.get("names", []))
                for _, destination in uploads:
                    if destination.exists() and not destination.is_file():
                        message = (
                            f"{destination.name} cannot be replaced because it "
                            "is not a file."
                        )
                        if is_async_upload:
                            return JsonResponse({"error": message}, status=400)
                        form.add_error("files", message)
                        return render(
                            request,
                            "storage/upload.html",
                            _upload_context(form),
                        )

            for uploaded, destination in uploads:
                if destination.name in approved_names and destination.exists():
                    staged_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            dir=folder,
                            delete=False,
                        ) as output:
                            staged_path = Path(output.name)
                            for chunk in uploaded.chunks():
                                output.write(chunk)
                        os.replace(staged_path, destination)
                    finally:
                        if staged_path and staged_path.exists():
                            staged_path.unlink()
                else:
                    with destination.open("xb") as output:
                        for chunk in uploaded.chunks():
                            output.write(chunk)

            if is_async_upload:
                return JsonResponse({"redirect_url": reverse("home")})
            return redirect("home")

    else:
        form = FileUploadForm()

    return render(
        request,
        "storage/upload.html",
        _upload_context(form),
    )


@login_required
def cloud_file(request, filename):
    folder = Path(settings.ANDROID_MEDIA_ROOT)
    path = folder / Path(filename).name

    if Path(filename).name != filename or not path.is_file():
        raise Http404("File not found")

    return FileResponse(path.open("rb"))


@login_required
@require_POST
def download_file(request, filename):
    folder = Path(settings.ANDROID_MEDIA_ROOT)
    path = folder / Path(filename).name

    if Path(filename).name != filename or not path.is_file():
        raise Http404("File not found")

    return FileResponse(
        path.open("rb"),
        as_attachment=True,
        filename=path.name,
    )


@login_required
@require_POST
def delete_file(request, filename):
    folder = Path(settings.ANDROID_MEDIA_ROOT)
    path = folder / Path(filename).name

    if Path(filename).name != filename or not path.is_file():
        raise Http404("File not found")

    path.unlink()
    return redirect("home")
