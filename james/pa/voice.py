"""Voice: listening and speaking for the companion.

Wraps JAMES's speech-to-text and text-to-speech providers with the PA
extras: the chosen look's voice, a mouth-level callback for lip-sync, and a
wake word. Listening and speaking happen off the UI thread.
"""

from __future__ import annotations

import contextlib
import re
import threading

from james.config import configure_settings
from james.voice.stt import TextSTT, build_stt
from james.voice.tts import build_tts

from .config import load_settings
from .looks import get_look

STT_PROVIDERS = [
    ("fish", "Fish Audio (OpenRouter)"),
    ("whisper_local", "Local Whisper"),
    ("whisper_api", "OpenAI Whisper API"),
    ("google", "Google Speech"),
    ("none", "Type only"),
]
TTS_PROVIDERS = [
    ("fish", "Fish Audio (OpenRouter)"),
    ("edge", "Edge voices"),
    ("pyttsx3", "System voice"),
    ("openai", "OpenAI"),
    ("elevenlabs", "ElevenLabs"),
    ("none", "Text only"),
]


class VoiceController:
    def __init__(self):
        self._lock = threading.RLock()
        self._tts = None
        self._stt = None
        self._speaking = False
        self.mouth = None  # mouth(level 0..1)
        self.on_wake = None  # on_wake()
        self.on_transcript = None  # on_transcript(text)

    # ---- providers -------------------------------------------------------
    def _tts_settings(self):
        settings = configure_settings().voice
        cfg = load_settings()
        look = get_look(cfg.look)
        settings.tts_provider = cfg.tts_provider or settings.tts_provider
        if settings.tts_provider == "fish":
            settings.fish_voice = cfg.voice_id or settings.fish_voice
        else:
            settings.edge_voice = cfg.voice_id or look.voice
        return settings

    def tts(self):
        with self._lock:
            if self._tts is None:
                try:
                    self._tts = build_tts(self._tts_settings())
                except Exception:
                    self._tts = None
            return self._tts

    def stt(self):
        with self._lock:
            if self._stt is None:
                try:
                    settings = configure_settings().voice
                    settings.stt_provider = load_settings().stt_provider or settings.stt_provider
                    self._stt = build_stt(settings)
                except Exception:
                    self._stt = None
            return self._stt

    # ---- speaking --------------------------------------------------------
    @property
    def speaking(self) -> bool:
        return self._speaking

    def speak(self, text: str) -> bool:
        """Speak ``text`` on a background thread. False if speech is off."""
        cfg = load_settings()
        text = _clean_for_speech(text)
        if not cfg.voice_enabled or not cfg.speak_replies or not text:
            return False
        provider = self.tts()
        if provider is None:
            return False

        def run():
            self._speaking = True
            try:
                _mouth(self, text, start=True)
                provider.speak(text)
            except Exception:
                pass
            finally:
                self._speaking = False
                _mouth(self, "", start=False)

        threading.Thread(target=run, daemon=True, name="pa-speak").start()
        return True

    # ---- listening -------------------------------------------------------
    def listen(self, *, timeout: float | None = None) -> str:
        """Blocking listen. Returns the transcript, or '' if nothing was said."""
        provider = self.stt()
        if provider is None or isinstance(provider, TextSTT):
            return ""
        try:
            return str(provider.listen() or "").strip()
        except Exception:
            return ""

    def listen_async(self, callback=None, *, wake: bool = False) -> threading.Thread:
        def run():
            text = self.listen()
            if not text:
                return
            if wake:
                word = (load_settings().wake_word or "").strip().lower()
                if word and word not in text.lower():
                    return
                if self.on_wake:
                    with contextlib.suppress(Exception):
                        self.on_wake()
            if callback:
                with contextlib.suppress(Exception):
                    callback(text)
            if self.on_transcript:
                with contextlib.suppress(Exception):
                    self.on_transcript(text)

        thread = threading.Thread(target=run, daemon=True, name="pa-listen")
        thread.start()
        return thread

    def reset(self) -> None:
        with self._lock:
            self._tts = None
            self._stt = None


def _mouth(controller: VoiceController, text: str, *, start: bool) -> None:
    callback = controller.mouth
    if not callback:
        return
    if not start:
        with contextlib.suppress(Exception):
            callback(0.0)
        return
    words = max(1, len(text.split()))
    seconds = max(1.0, min(20.0, words / 2.6))

    def animate():
        import time

        end = time.time() + seconds
        step = 0
        while time.time() < end and controller.speaking:
            level = 0.25 + 0.55 * abs(((step % 7) / 3.5) - 1.0)
            try:
                callback(level)
            except Exception:
                return
            step += 1
            time.sleep(0.09)
        with contextlib.suppress(Exception):
            callback(0.0)

    threading.Thread(target=animate, daemon=True, name="pa-mouth").start()


_ADDRESS = re.compile(r"^\s*(hey|hi|ok|okay|yo)?\s*(james|jarvis|pixel|pa)\b[,.!:]?\s*", re.IGNORECASE)


def _clean_for_speech(text: str) -> str:
    out = re.sub(r"```.*?```", " code block ", str(text or ""), flags=re.DOTALL)
    out = re.sub(r"`([^`]*)`", r"\1", out)
    out = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", out)
    out = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", out)
    out = re.sub(r"https?://\S+", " link ", out)
    out = re.sub(r"[*_#>]+", "", out)
    out = _ADDRESS.sub("", out)
    return " ".join(out.split())[:1200]


voice = VoiceController()


__all__ = ["VoiceController", "voice"]
