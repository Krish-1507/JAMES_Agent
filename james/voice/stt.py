"""Speech-to-text providers.

* ``whisper_local`` — fully offline transcription via openai-whisper.
* ``whisper_api``   — OpenAI's cloud Whisper.
* ``google``        — Google Speech Recognition (no key required).
* ``none``          — falls back to typed text input.
"""

from __future__ import annotations

import base64
import tempfile
from typing import TYPE_CHECKING

from ..config import VoiceSettings

if TYPE_CHECKING:
    import speech_recognition as sr


class STTProvider:
    def listen(self) -> str:
        raise NotImplementedError


class GoogleSTT(STTProvider):
    def __init__(self, mic_index=None):
        self.mic_index = mic_index

    def listen(self) -> str:
        import speech_recognition as sr

        r = sr.Recognizer()
        with sr.Microphone(device_index=self.mic_index) as src:
            r.adjust_for_ambient_noise(src, duration=0.3)
            audio = r.listen(src)
        try:
            return r.recognize_google(audio)
        except sr.UnknownValueError:
            return ""
        except sr.RequestError:
            return ""


class FishAudioSTT(STTProvider):
    """Fish Audio transcription through OpenRouter's speech-to-text endpoint."""

    URL = "https://openrouter.ai/api/v1/audio/transcriptions"

    def __init__(
        self,
        api_key: str,
        model: str = "fish-audio/transcribe-2-pro:free",
        mic_index=None,
    ):
        self.api_key = api_key
        self.model = model
        self.mic_index = mic_index

    def listen(self) -> str:
        audio = _record(self.mic_index)
        if not audio:
            return ""
        import requests

        response = requests.post(
            self.URL,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={
                "model": self.model,
                "input_audio": {
                    "data": base64.b64encode(audio.get_wav_data()).decode("ascii"),
                    "format": "wav",
                },
            },
            timeout=60,
        )
        response.raise_for_status()
        return str(response.json().get("text") or "").strip()


class WhisperApiSTT(STTProvider):
    def __init__(self, api_key: str, mic_index=None):
        from openai import OpenAI

        self.client = OpenAI(api_key=api_key)
        self.mic_index = mic_index

    def listen(self) -> str:
        audio = _record(self.mic_index)
        if not audio:
            return ""
        path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(audio.get_wav_data())
                path = f.name
            with open(path, "rb") as fh:
                resp = self.client.audio.transcriptions.create(model="whisper-1", file=fh)
            return resp.text or ""
        finally:
            if path:
                try:
                    import os

                    os.unlink(path)
                except OSError:
                    pass


class WhisperLocalSTT(STTProvider):
    def __init__(self, mic_index=None, model="base"):
        import whisper

        self.model = whisper.load_model(model)
        self.mic_index = mic_index

    def listen(self) -> str:
        audio = _record(self.mic_index)
        if not audio:
            return ""
        path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(audio.get_wav_data())
                path = f.name
            result = self.model.transcribe(path)
            return result.get("text", "").strip()
        finally:
            if path:
                try:
                    import os

                    os.unlink(path)
                except OSError:
                    pass


class TextSTT(STTProvider):
    def listen(self) -> str:
        try:
            return input("You: ").strip()
        except EOFError:
            return ""


def _record(mic_index=None) -> sr.AudioData | None:
    import speech_recognition as sr

    r = sr.Recognizer()
    with sr.Microphone(device_index=mic_index) as src:
        r.adjust_for_ambient_noise(src, duration=0.3)
        return r.listen(src)


def build_stt(cfg: VoiceSettings) -> STTProvider:
    if cfg.stt_provider == "none" or not cfg.enabled:
        return TextSTT()
    try:
        if cfg.stt_provider == "fish":
            if not cfg.openrouter_api_key:
                return TextSTT()
            return FishAudioSTT(cfg.openrouter_api_key, cfg.fish_stt_model, cfg.mic_device_index)
        if cfg.stt_provider == "whisper_api":
            return WhisperApiSTT(cfg.whisper_api_key, cfg.mic_device_index)
        if cfg.stt_provider == "whisper_local":
            return WhisperLocalSTT(cfg.mic_device_index)
        return GoogleSTT(cfg.mic_device_index)
    except ImportError:
        # Optional provider dependency missing — fall back to typed input.
        return TextSTT()
