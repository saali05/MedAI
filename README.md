# 🩺 MedAI

> Upload consultation audio, get a structured clinical record you can search, edit and export as PDF.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white) ![Django](https://img.shields.io/badge/Django-092E20?logo=django) ![Groq](https://img.shields.io/badge/Groq-Whisper_%2B_Llama-F55036)

## 🎙️ How it works
```mermaid
flowchart LR
    A[Audio upload] --> B[Whisper large-v3<br/>transcription]
    B --> C[Speaker labelling]
    C --> D[Llama 3.3 70B<br/>clinical structuring]
    D --> E[Review and edit]
    E --> F[PDF report]
```

## ✨ Features
- User registration and login
- Patient search and history
- Editable transcriptions and medical records
- PDF export with QR code
- Admin dashboard

## 🚀 Quick start
```bash
git clone https://github.com/saali05/MedAI.git
cd MedAI
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install django djangorestframework django-jazzmin groq reportlab "qrcode[pil]" python-dotenv
python manage.py makemigrations transcription
python manage.py migrate
python manage.py runserver
```

Create a `.env` file:
```env
GROQ_API_KEY=your-key
```
Open http://127.0.0.1:8000.

## ⚠️ Disclaimer
AI output can be wrong. A qualified clinician must check every record. Do not upload real patient data.
