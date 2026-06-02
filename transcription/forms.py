from django import forms
from .models import Transcription

class AudioUploadForm(forms.ModelForm):
    class Meta:
        model  = Transcription
        fields = ['audio_file']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['audio_file'].required = False  # ← ADD THIS

class AudioUploadForm(forms.ModelForm):
    class Meta:
        model  = Transcription
        fields = ['audio_file']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['audio_file'].required = False

    def clean_audio_file(self):
        audio = self.cleaned_data.get('audio_file')
        if audio:
            # Max 25MB (Groq limit)
            if audio.size > 25 * 1024 * 1024:
                raise forms.ValidationError('File too large. Max size is 25MB.')
            # Check format
            allowed = ['audio/mpeg', 'audio/wav', 'audio/webm',
                      'audio/mp4', 'audio/ogg', 'audio/flac']
            if hasattr(audio, 'content_type') and audio.content_type not in allowed:
                raise forms.ValidationError('Unsupported format. Use MP3, WAV, or WebM.')
        return audio