"""Turns speech into text and text into speech, using OpenAI's audio models."""

from openai import OpenAI

from backend.config import SPEECH_TO_TEXT_MODEL, TEXT_TO_SPEECH_MODEL, VOICE_NAME

client = OpenAI()

SPEAKING_STYLE = {
    "slow": "Speak slowly, warmly and very clearly, with short pauses between sentences.",
    "normal": "Speak warmly, calmly and clearly, at a relaxed pace.",
    "fast": "Speak warmly and clearly, at a normal conversational pace.",
}


def speech_to_text(audio: bytes, filename: str = "speech.wav") -> str:
    """Write down what the user said in a short audio recording."""
    result = client.audio.transcriptions.create(
        model=SPEECH_TO_TEXT_MODEL,
        file=(filename, audio),
    )
    return result.text.strip()


def text_to_speech(text: str, speed: str = "normal") -> bytes:
    """Turn text into spoken audio (MP3), using the user's preferred speaking speed."""
    response = client.audio.speech.create(
        model=TEXT_TO_SPEECH_MODEL,
        voice=VOICE_NAME,
        input=text,
        instructions=SPEAKING_STYLE.get(speed, SPEAKING_STYLE["normal"]),
        response_format="mp3",
    )
    return response.content