# transcription/ai_pipeline.py
import time
import os
import json
from groq import Groq


def transcribe_audio(audio_path: str) -> list:
    client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

    print(
        "Audio size:",
        round(os.path.getsize(audio_path) / (1024 * 1024), 2),
        "MB"
    )

    with open(audio_path, "rb") as audio_file:

        audio_data = audio_file.read()

        for attempt in range(3):

            try:

                transcription = client.audio.transcriptions.create(
                    file=(os.path.basename(audio_path), audio_data),
                    model="whisper-large-v3",
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                    prompt="""
                    This is a real medical consultation.

                    The conversation may contain:
                    - Malayalam
                    - English
                    - Manglish

                    Accurately transcribe speaker turns.
                    Keep medical terminology intact.
                    """
                )

                print("Whisper transcription successful")
                break

            except Exception as e:

                print(f"Whisper retry {attempt + 1}/3 failed:")
                print(str(e))

                if attempt == 2:
                    raise

                time.sleep(5)

    segments = []

    for seg in transcription.segments:

        if isinstance(seg, dict):

            segments.append({
                "start": round(seg["start"], 2),
                "end": round(seg["end"], 2),
                "text": seg["text"].strip()
            })

        else:

            segments.append({
                "start": round(seg.start, 2),
                "end": round(seg.end, 2),
                "text": seg.text.strip()
            })

    print(f"DEBUG: transcribed {len(segments)} segments")

    return segments


def process_nlp(segments):
    """Label speakers and return (processed_text, entities)"""
    labeled = []
    for i, seg in enumerate(segments):
        text       = seg["text"].strip() if isinstance(seg, dict) else seg.text.strip()
        text_lower = text.lower()

        doctor_keywords = [
        'prescribe',
        'take this',
        'you should',
        'i recommend',
        'diagnosis',
        'you have',
        'come back',
        'follow up',
        'medicine',
        'tablet',
        'mg',
        'dose',
        'twice',
        'thrice',
        'examination',
        'let me check',
        'allergies',
        'blood pressure',
        'temperature',
        'prescription',
        'treatment',

        # Malayalam
        'മരുന്ന്',
        'ടാബ്ലറ്റ്',
        'ഇഞ്ചക്ഷൻ',
        'ഫോളോ അപ്പ്',
        'ബ്ലഡ് പ്രഷർ',
        'ചെക്ക് ചെയ്യാം',
        ]
        patient_keywords = [
        'i have',
        'i feel',
        'my',
        'pain',
        'since',
        'days ago',
        'week',
        'hurts',
        'ache',
        'vomiting',
        'fever',
        'cough',
        'headache',
        "i don't",
        'not able',
        'difficult',
        'bleeding',
        'swelling',

        # Malayalam
        'എനിക്ക്',
        'വേദന',
        'പനി',
        'ചുമ',
        'തലവേദന',
        'ശരീരവേദന',
        'ഛർദ്ദി',
        'തുമ്മൽ',
        ]

        doctor_score  = sum(1 for k in doctor_keywords  if k in text_lower)
        patient_score = sum(1 for k in patient_keywords if k in text_lower)

        if i == 0:
            role = "Doctor"

        elif doctor_score > patient_score:
            role = "Doctor"

        elif patient_score > doctor_score:
            role = "Patient"

        elif text.endswith("?"):
            role = "Doctor"

        else:
            prev_role = labeled[-1]["role"] if labeled else "Doctor"

            if prev_role == "Doctor":
                role = "Patient"
            else:
                role = "Doctor"

        labeled.append({
            "start": seg.get("start", 0) if isinstance(seg, dict) else seg.start,
            "end":   seg.get("end",   0) if isinstance(seg, dict) else seg.end,
            "text":  text,
            "role":  role,
        })

    # Return (processed_text, entities) tuple as views.py expects
    processed_text = "\n".join(
        f"[{seg['role']}]: {seg['text']}" for seg in labeled
    )
    entities = labeled
    return processed_text, entities

def structure_clinical_document(labeled_segments: list) -> dict:
    conversation_text = "\n".join(
        f"[{seg['role']}]: {seg['text']}"
        for seg in labeled_segments
        if seg["text"].strip()
    )

    client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

    prompt = f"""You are an expert medical scribe with 20 years of experience.
You are transcribing a real doctor-patient consultation.

IMPORTANT RULES:
- Extract information ONLY from what was actually said
- If the doctor mentions a medicine → put in prescription
- If doctor says "come back in X days" → put in follow_up
- If patient describes pain/symptoms → put in chief_complaint and present_illness
- Dates, durations, severity — include all details
- For Malayalam mixed with English — understand both and extract correctly
- Write output ONLY in English regardless of input language
- If a field is truly not discussed → write "Not mentioned"

Return ONLY this JSON, no markdown, no explanation:

{{
  "chief_complaint": "main symptom the patient came for, with duration",
  "present_illness": "detailed description including severity, timing, associated symptoms",
  "examination": "any physical examination findings mentioned",
  "diagnosis": "doctor's diagnosis or suspected condition",
  "prescription": "all medicines with dosage and frequency if mentioned",
  "treatment_plan": "treatment approach, lifestyle advice",
  "follow_up": "when to return or next steps",
  "vitals": "BP, temperature, pulse, weight, SpO2 if mentioned",
  "history": "past medical history, allergies, family history"
}}

Doctor-Patient Conversation:
{conversation_text}"""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,   # ← lower = more accurate, less creative
        max_tokens=1500,
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        return {"error": "Could not parse", "raw": raw}
    
