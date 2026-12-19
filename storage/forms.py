from django import forms

MAX_FILES_PER_UPLOAD = 500


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        clean_file = super().clean
        if isinstance(data, (list, tuple)):
            if not data:
                return clean_file(data, initial)
            return [clean_file(file, initial) for file in data]
        return [clean_file(data, initial)]


class FileUploadForm(forms.Form):
    files = MultipleFileField(
        label="Files",
        widget=MultipleFileInput(
            attrs={
                "accept": "image/*,video/*,application/*,text/*,audio/*",
            }
        ),
    )

    def clean_files(self):
        files = self.cleaned_data["files"]
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise forms.ValidationError(
                f"You can upload a maximum of {MAX_FILES_PER_UPLOAD} files at a time."
            )
        return files