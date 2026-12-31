"""Speech to text and text to speech for CareConnect, using OpenAI audio models."""

import io
import wave
from array import array

from openai import OpenAI

from backend.config import OPENAI_API_KEY, SPEECH_TO_TEXT_MODEL, TEXT_TO_SPEECH_MODEL, VOICE_NAME

client = OpenAI(api_key=OPENAI_API_KEY)

BASE_STYLE = (
    "Always speak in British English. Sound like a modern, friendly voice assistant: natural, warm, confident "
    "and clear, with crisp words and lively expression. Never sound robotic, flat or sleepy. "
)

SPEAKING_STYLE = {
    "slow": BASE_STYLE + "Speak a little slower than a normal conversation, but keep it natural and flowing.",
    "normal": BASE_STYLE + "Speak at a normal conversational pace, like a person chatting naturally. Do not drag words.",
    "fast": BASE_STYLE + "Speak at a brisk, energetic pace, while keeping every word clear.",
}

LISTENING_HINT = (
    "A person in the UK is talking to their voice assistant, CareConnect. They may ask about their tablets "
    "and medicines, appointments with the GP, dentist or hospital, their shopping list, reminders and alarms, "
    "or ask it to call or message family such as their daughter, son or carer."
)


def clean_wav(audio: bytes) -> bytes:
    """Rewrite a browser recording as a standard mono 16-bit WAV file, which every speech model accepts."""
    try:
        with wave.open(io.BytesIO(audio)) as source:
            channels = source.getnchannels()
            rate = source.getframerate()
            width = source.getsampwidth()
            frames = source.readframes(source.getnframes())
    except (wave.Error, EOFError):
        return audio
    if width != 2:
        return audio

    samples = array("h", frames)
    if channels == 2:
        samples = samples[0::2]  # keep the left channel: both channels carry the same voice

    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(rate)
        target.writeframes(samples.tobytes())
    return output.getvalue()


def speech_to_text(audio: bytes) -> str:
    """Turn a voice recording into text."""
    result = client.audio.transcriptions.create(
        model=SPEECH_TO_TEXT_MODEL,
        file=("speech.wav", clean_wav(audio), "audio/wav"),
        language="en",
        prompt=LISTENING_HINT,
    )
    return result.text.strip()


SOFT_VOICE = "shimmer"
SOFT_STYLE = (
    "Speak softly and warmly, like a kind, patient nurse talking to an older person. "
    "Gentle, calm and reassuring, never loud or sharp. Clear words, a light smile in the voice."
)


def text_to_speech(text: str, speed: str = "normal") -> bytes:
    """Turn text into spoken audio (MP3) in a natural, clear voice, at the speed the user chose."""
    response = client.audio.speech.create(
        model=TEXT_TO_SPEECH_MODEL,
        voice=SOFT_VOICE,
        input=text,
        instructions=SOFT_STYLE + " " + SPEAKING_STYLE.get(speed, SPEAKING_STYLE["normal"]),
        response_format="mp3",
    )
    return response.content