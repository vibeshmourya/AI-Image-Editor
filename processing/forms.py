from pathlib import Path

from django import forms
from django.conf import settings

from .models import ProcessedImage, UploadedImage


class ImageUploadForm(forms.ModelForm):
    class Meta:
        model = UploadedImage
        fields = ('image',)
        widgets = {
            'image': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
        }

    def clean_image(self):
        image = self.cleaned_data['image']
        _validate_image_file(image)
        return image


class BackgroundBlurForm(forms.Form):
    blur_intensity = forms.IntegerField(
        min_value=5,
        max_value=75,
        initial=25,
        widget=forms.NumberInput(
            attrs={'class': 'form-range', 'type': 'range', 'step': '2'}
        ),
    )

    def clean_blur_intensity(self):
        value = self.cleaned_data['blur_intensity']
        return value if value % 2 == 1 else value + 1


class EnhancementForm(forms.Form):
    brightness = forms.FloatField(
        min_value=0.5,
        max_value=2.0,
        initial=1.0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
    )
    contrast = forms.FloatField(
        min_value=0.5,
        max_value=2.0,
        initial=1.0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
    )
    sharpness = forms.FloatField(
        min_value=0.0,
        max_value=3.0,
        initial=1.0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
    )


class FaceSwapForm(forms.Form):
    source_image = forms.ImageField(
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    def clean_source_image(self):
        image = self.cleaned_data['source_image']
        _validate_image_file(image)
        return image


class TextRemovalForm(forms.Form):
    confidence_threshold = forms.FloatField(
        min_value=0.1,
        max_value=0.9,
        initial=0.4,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
    )


class ObjectRemovalForm(forms.Form):
    x = forms.IntegerField(min_value=0, widget=forms.HiddenInput())
    y = forms.IntegerField(min_value=0, widget=forms.HiddenInput())
    width = forms.IntegerField(min_value=1, widget=forms.HiddenInput())
    height = forms.IntegerField(min_value=1, widget=forms.HiddenInput())


class HeavyToolForm(forms.Form):
    tool = forms.ChoiceField(
        choices=(
            (ProcessedImage.TOOL_FACE_SWAP, 'Face Swap'),
            (ProcessedImage.TOOL_TEXT_REMOVAL, 'Text Removal'),
            (ProcessedImage.TOOL_OBJECT_REMOVAL, 'Object Removal'),
        )
    )


def _validate_image_file(image):
    extension = Path(image.name).suffix.lower().lstrip('.')
    if extension not in settings.IMAGESTUDIO_ALLOWED_EXTENSIONS:
        raise forms.ValidationError('Upload a JPG, JPEG, PNG, or WEBP image.')
    if image.size > settings.IMAGESTUDIO_MAX_UPLOAD_SIZE:
        max_mb = settings.IMAGESTUDIO_MAX_UPLOAD_SIZE // (1024 * 1024)
        raise forms.ValidationError(f'Image files must be {max_mb} MB or smaller.')
