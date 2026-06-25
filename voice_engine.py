"""
voice_engine.py
----------------
Handles microphone capture, speech-to-text, and matching spoken words
against the student roster (roll number + name).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

import speech_recognition as sr
from rapidfuzz import fuzz, process

# Map spoken number words -> digits, so "roll number five" works as well as "5".
_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


@dataclass
class MatchResult:
    transcript: str
    matched_roll_numbers: list[int]
    matched_names: list[str]      # canonical names from the roster
    unmatched_tokens: list[str]   # spoken bits we could not confidently match


def words_to_numbers(text: str) -> list[int]:
    """Extract integers from text, supporting digits and simple number words."""
    found: list[int] = []

    # Plain digits, e.g. "5", "12"
    for m in re.findall(r"\b\d{1,3}\b", text):
        found.append(int(m))

    # Number words, including simple compounds like "twenty one"
    tokens = re.findall(r"[a-z]+", text.lower())
    i = 0
    while i < len(tokens):
        w = tokens[i]
        if w in _NUMBER_WORDS:
            val = _NUMBER_WORDS[w]
            # Handle "twenty one" style compounds (tens + ones)
            if val % 10 == 0 and val >= 20 and i + 1 < len(tokens):
                nxt = tokens[i + 1]
                if nxt in _NUMBER_WORDS and _NUMBER_WORDS[nxt] < 10:
                    val += _NUMBER_WORDS[nxt]
                    i += 1
            found.append(val)
        i += 1

    # De-duplicate while preserving order
    seen: set[int] = set()
    ordered: list[int] = []
    for n in found:
        if n not in seen:
            seen.add(n)
            ordered.append(n)
    return ordered


def match_against_roster(
    transcript: str,
    roster: dict[int, str],
    name_threshold: int = 80,
) -> MatchResult:
    """
    Given a transcript and a {roll_number: name} roster, return which roll
    numbers and names were spoken.
    """
    transcript = (transcript or "").strip()
    matched_rolls: list[int] = []
    matched_names: list[str] = []

    # 1) Roll numbers spoken in the transcript
    valid_rolls = set(roster.keys())
    for n in words_to_numbers(transcript):
        if n in valid_rolls and n not in matched_rolls:
            matched_rolls.append(n)
            if roster[n] not in matched_names:
                matched_names.append(roster[n])

    # 2) Fuzzy-match names. Slide over the transcript and compare against
    #    each roster name; this tolerates partial / mis-heard names.
    names = list(roster.values())
    name_to_roll = {v: k for k, v in roster.items()}
    lowered = transcript.lower()
    for name in names:
        score = fuzz.partial_ratio(name.lower(), lowered)
        if score >= name_threshold:
            roll = name_to_roll[name]
            if roll not in matched_rolls:
                matched_rolls.append(roll)
            if name not in matched_names:
                matched_names.append(name)

    matched_set = {n.lower() for n in matched_names}
    unmatched = [
        tok for tok in re.findall(r"[a-zA-Z]+", transcript)
        if tok.lower() not in _NUMBER_WORDS and tok.lower() not in matched_set
    ]

    return MatchResult(
        transcript=transcript,
        matched_roll_numbers=matched_rolls,
        matched_names=matched_names,
        unmatched_tokens=unmatched,
    )


def transcribe_from_microphone(
    timeout: float = 6.0,
    phrase_time_limit: float = 15.0,
    engine: str | None = None,
) -> str:
    """
    Listen on the default microphone and return the recognised text.
    Raises RuntimeError with a friendly message on failure.
    """
    engine = (engine or os.getenv("SPEECH_ENGINE", "google")).lower()
    recognizer = sr.Recognizer()

    try:
        mic = sr.Microphone()
    except (OSError, AttributeError) as exc:  # no mic / PyAudio missing
        raise RuntimeError(
            "No microphone found (or PyAudio is not installed). "
            "Check your mic and run: pip install PyAudio"
        ) from exc

    with mic as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.6)
        try:
            audio = recognizer.listen(
                source, timeout=timeout, phrase_time_limit=phrase_time_limit
            )
        except sr.WaitTimeoutError as exc:
            raise RuntimeError("Didn't hear anything. Try speaking again.") from exc

    return transcribe_audio(audio, recognizer, engine)


def transcribe_audio(audio, recognizer: sr.Recognizer, engine: str) -> str:
    """Transcribe a captured AudioData object using the configured engine."""
    try:
        if engine == "whisper":
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise RuntimeError(
                    "SPEECH_ENGINE=whisper but OPENAI_API_KEY is empty in .env"
                )
            return recognizer.recognize_whisper_api(audio, api_key=api_key)
        # Default: free Google Web Speech API (needs internet)
        return recognizer.recognize_google(audio)
    except sr.UnknownValueError as exc:
        raise RuntimeError("Could not understand the audio.") from exc
    except sr.RequestError as exc:
        raise RuntimeError(f"Speech service error: {exc}") from exc
