# 🎙️ Voice-Based Student Attendance

Mark attendance by **speaking**. Call out a student's roll number and/or name
(e.g. *"Roll number five, Sneha Reddy"*) and the app transcribes your voice,
marks that student **Present**, and **auto-marks everyone else Absent**.

## Features

- 🎧 **Voice capture** from your microphone (with a typed fallback if there's no mic).
- 🔢 **Roll number + name detection** — understands digits ("5") and words ("five"),
  plus fuzzy name matching so slightly mis-heard names still match.
- ✅ **Auto-fill**: everyone starts Absent; called students flip to Present.
- ❌ **Auto-detected absentees** shown live.
- ✏️ Editable attendance sheet to correct any mistakes by hand.
- 💾 Download or save the day's record as a timestamped CSV.

## Project layout

| File | Purpose |
|------|---------|
| `app.py` | Streamlit UI: voice capture, attendance sheet, save/download |
| `voice_engine.py` | Microphone capture, speech-to-text, roll/name matching |
| `students.csv` | The class roster (`roll_number,name`) — edit this for your class |
| `.env` | Your secrets (ignored by git) |
| `.env.example` | Template for `.env` |
| `requirements.txt` | Python dependencies |

## Setup

The virtual environment is already created in `venv/`. Activate it and install deps:

```powershell
# Windows PowerShell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **Note on PyAudio:** the microphone needs PyAudio. It usually installs from a
> prebuilt wheel on Python 3.12. If it fails, install
> [pipwin](https://pypi.org/project/pipwin/) or download a matching wheel from
> [PyPI](https://pypi.org/project/PyAudio/). You can still use the **typed
> fallback** box in the app without a mic.

## Configure

1. Copy `.env.example` → `.env` (already done for you) and review the values.
2. Edit `students.csv` to list your real students.

`.env` keys:

- `SECRET_KEY` — random app secret (already generated).
- `SPEECH_ENGINE` — `google` (free, needs internet) or `whisper` (OpenAI API).
- `OPENAI_API_KEY` — only needed when `SPEECH_ENGINE=whisper`.

## Run

```powershell
streamlit run app.py
```

Then in the browser:

1. Click **Listen** and call out roll numbers / names.
2. Watch the sheet auto-fill Present/Absent.
3. Fix anything by ticking the checkboxes.
4. **Download CSV** or **Save** the record.
