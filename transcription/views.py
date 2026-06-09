import os
import traceback
import base64

from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.core.files.base import ContentFile
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from django.db.models import Count
from django.utils import timezone
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
import datetime

from .models import AudioRecord, Transcript, ClinicalDocument, Transcription
from .ai_pipeline import transcribe_audio, process_nlp, structure_clinical_document
from .exports import generate_pdf


# ══════════════════════════════════════════════════════════════════════════════
#  ADMIN DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

@staff_member_required
def admin_dashboard(request):
    context = {
        'total_users':      User.objects.count(),
        'total_records':    AudioRecord.objects.count(),
        'total_documents':  ClinicalDocument.objects.count(),
        'approved_documents': ClinicalDocument.objects.filter(is_approved=True).count(),
        'recent_records':   AudioRecord.objects.order_by('-uploaded_at')[:10],
    }
    return render(request, 'transcription/admin_dashboard.html', context)


# ══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

@login_required
def dashboard(request):
    records = (
        AudioRecord.objects
        .filter(doctor=request.user)
        .select_related('transcript__clinicaldocument')
        .order_by('-uploaded_at')
    )
    return render(request, 'transcription/dashboard.html', {'records': records})


# ══════════════════════════════════════════════════════════════════════════════
#  UPLOAD / RECORD AUDIO
# ══════════════════════════════════════════════════════════════════════════════

@login_required
def upload_audio(request):
    if request.method != 'POST':
        return render(request, 'transcription/upload.html')

    patient_name    = request.POST.get('patient_name', '').strip()
    patient_age     = request.POST.get('patient_age', '').strip()
    patient_gender  = request.POST.get('patient_gender', '').strip()
    patient_contact = request.POST.get('patient_contact', '').strip()

    # ── Get audio file ────────────────────────────────────────────────────────
    audio_file = request.FILES.get('audio_file')

    # ── Fallback: base64 recorded audio ──────────────────────────────────────
    if not audio_file:
        recorded_audio = request.POST.get('recorded_audio', '').strip()
        if recorded_audio and ';base64,' in recorded_audio:
            try:
                header, encoded = recorded_audio.split(';base64,', 1)
                # Get extension from mime type
                mime = header.replace('data:', '')
                ext  = mime.split('/')[-1].split(';')[0]
                if ext not in ['webm', 'ogg', 'wav', 'mp4', 'mp3']:
                    ext = 'webm'
                audio_bytes = base64.b64decode(encoded)
                if len(audio_bytes) < 100:
                    raise ValueError("Recording too small — likely empty")
                audio_file = ContentFile(audio_bytes, name=f'recording.{ext}')
                print(f"DEBUG: Decoded recording — {len(audio_bytes)} bytes, ext={ext}")
            except Exception as e:
                print(f"DEBUG: Recording decode error — {e}")
                messages.error(request, f'Recording decode failed: {e}')
                return render(request, 'transcription/upload.html')

    # ── Nothing received ──────────────────────────────────────────────────────
    if not audio_file:
        messages.error(request, 'No audio file received. Please upload a file or record live audio.')
        return render(request, 'transcription/upload.html')

    print(f"DEBUG: audio_file name={getattr(audio_file, 'name', 'unknown')} size={getattr(audio_file, 'size', '?')}")

    # ── Save AudioRecord ──────────────────────────────────────────────────────
    record = AudioRecord.objects.create(
        doctor=request.user,
        audio_file=audio_file,
    )

    try:
        audio_path = record.audio_file.path
        print(f"DEBUG: audio_path={audio_path}")

        # Transcribe
        raw_text = transcribe_audio(audio_path)
        print(f"DEBUG: transcribed {len(raw_text)} segments")

        # NLP
        processed_text, entities = process_nlp(raw_text)

        # Save transcript
        transcript = Transcript.objects.create(
            audio=record,
            raw_text=str(raw_text),
            processed_text=processed_text,
        )

        # Structure clinical doc
        print("========== LOADED UPDATED VIEWS.PY ==========")
        print("CALLING structure_clinical_document(entities)")
        sections = structure_clinical_document(entities)
        print(f"DEBUG: sections keys={list(sections.keys())}")

        # Save clinical document
        clinical_doc = ClinicalDocument.objects.create(
            transcript=transcript,
            patient_name=patient_name,
            patient_age=patient_age,
            patient_gender=patient_gender,
            patient_contact=patient_contact,
            **sections,
        )

        messages.success(request, 'Transcription complete! Review and edit the document below.')
        return redirect('view_document', pk=clinical_doc.pk)

    except Exception as e:
        traceback.print_exc()
        record.delete()
        messages.error(request, f'AI pipeline error: {str(e)}')
        return render(request, 'transcription/upload.html')


# ══════════════════════════════════════════════════════════════════════════════
#  VIEW / EDIT CLINICAL DOCUMENT
# ══════════════════════════════════════════════════════════════════════════════

@login_required
def view_document(request, pk):
    doc = get_object_or_404(
        ClinicalDocument, pk=pk,
        transcript__audio__doctor=request.user,
    )

    if request.method == 'POST':
        editable = ['patient_name', 'chief_complaint', 'history',
                    'examination', 'diagnosis', 'prescription',
                    'treatment_plan', 'follow_up']
        for field in editable:
            setattr(doc, field, request.POST.get(field, ''))

        if 'approve' in request.POST:
            doc.is_approved = True
            messages.success(request, 'Document approved and finalised.')
        else:
            messages.success(request, 'Changes saved successfully.')

        doc.save()
        return redirect('view_document', pk=pk)

    return render(request, 'transcription/document.html', {'doc': doc})


# ══════════════════════════════════════════════════════════════════════════════
#  EXPORT PDF
# ══════════════════════════════════════════════════════════════════════════════

@login_required
def export_pdf(request, pk):
    from .exports import generate_pdf, export_transcription_pdf

    # Try ClinicalDocument first
    try:
        doc = ClinicalDocument.objects.get(
            pk=pk,
            transcript__audio__doctor=request.user,
        )
        pdf_bytes = generate_pdf(doc)
        patient  = (doc.patient_name or 'patient').replace(' ', '_').lower()
        date_str = doc.created_at.strftime('%Y%m%d')
        filename = f'DocAI_{patient}_{date_str}_{doc.pk:05d}.pdf'
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
    except ClinicalDocument.DoesNotExist:
        pass
    except Exception as e:
        traceback.print_exc()
        messages.error(request, f'PDF export failed: {e}')
        return redirect('view_document', pk=pk)

    # Fallback: Transcription model
    transcription = Transcription.objects.filter(pk=pk).first()
    if transcription:
        try:
            return export_transcription_pdf(transcription, request.user)
        except Exception as e:
            traceback.print_exc()
            messages.error(request, f'PDF export failed: {e}')
            return redirect('transcription_detail', pk=pk)

    messages.error(request, 'Record not found.')
    return redirect('dashboard')


# ══════════════════════════════════════════════════════════════════════════════
#  EXPORT DOCX
# ══════════════════════════════════════════════════════════════════════════════


#  REGISTER
# ══════════════════════════════════════════════════════════════════════════════

def register_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'registration/register.html', {'form': form})


# ══════════════════════════════════════════════════════════════════════════════
#  TRANSCRIPTION VIEWS
# ══════════════════════════════════════════════════════════════════════════════

def transcription_detail(request, pk):
    t = get_object_or_404(Transcription, pk=pk)
    return render(request, 'transcription/detail.html', {'transcription': t})


def transcription_list(request):
    transcriptions = Transcription.objects.order_by('-created_at')
    return render(request, 'transcription/list.html', {'transcriptions': transcriptions})


def search_patient(request):
    query = request.GET.get('q', '').strip()
    results = []
    if query:
        results = Transcription.objects.filter(
            patient_name__icontains=query
        ).values('patient_name').distinct()
    return render(request, 'transcription/search.html', {
        'results': results, 'query': query
    })


def patient_history(request, patient_name):
    records = Transcription.objects.filter(
        patient_name__icontains=patient_name
    ).order_by('-created_at')
    return render(request, 'transcription/patient_history.html', {
        'records': records, 'patient_name': patient_name
    })


def edit_transcription(request, pk):
    t = get_object_or_404(Transcription, pk=pk)
    if request.method == 'POST':
        t.patient_name         = request.POST.get('patient_name', t.patient_name)
        t.patient_age          = request.POST.get('patient_age', t.patient_age)
        t.patient_gender       = request.POST.get('patient_gender', t.patient_gender)
        t.patient_contact      = request.POST.get('patient_contact', t.patient_contact)
        t.chief_complaint      = request.POST.get('chief_complaint', '')
        t.present_illness      = request.POST.get('present_illness', '')
        t.diagnosis            = request.POST.get('diagnosis', '')
        t.prescription         = request.POST.get('prescription', '')
        t.treatment_plan       = request.POST.get('treatment_plan', '')
        t.follow_up            = request.POST.get('follow_up', '')
        t.vitals               = request.POST.get('vitals', '')
        t.past_medical_history = request.POST.get('past_medical_history', '')
        t.save()
        messages.success(request, 'Transcription updated successfully!')
        return redirect('transcription_detail', pk=pk)
    return render(request, 'transcription/edit.html', {'t': t})