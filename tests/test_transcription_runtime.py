import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from voice.transcription import TranscriptionResolution
from voice.transcription_runtime import WhisperTranscriptionConfig, transcribe_audio


class _Segment:
    def __init__(self, text):
        self.text = text


class _Model:
    def __init__(self, calls):
        self.calls = calls

    def transcribe(self, path, **kwargs):
        self.calls.append((path, kwargs))
        return [_Segment(" abrir "), _Segment("chrome")], SimpleNamespace(language_probability=0.9)


class TranscriptionRuntimeTests(unittest.TestCase):
    def test_rejects_audio_without_signal(self):
        result = self._transcribe(audio_has_signal=lambda _audio: False)

        self.assertFalse(result.ok)
        self.assertEqual(result.error, "Nao detectei fala no microfone.")

    def test_transcribes_with_model_and_removes_temp_file(self):
        calls = []
        temp_paths = []

        def save_temp_wav(_audio):
            handle = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
            handle.close()
            temp_paths.append(handle.name)
            return handle.name

        result = self._transcribe(calls=calls, save_temp_wav=save_temp_wav)

        self.assertTrue(result.ok)
        self.assertEqual(result.text, "abrir chrome")
        self.assertEqual(calls[0][1]["beam_size"], 5)
        self.assertFalse(os.path.exists(temp_paths[0]))

    def test_returns_resolution_error_from_text_resolver(self):
        result = self._transcribe(
            resolve_transcription_text=lambda *_args, **_kwargs: TranscriptionResolution(
                ok=False,
                text="",
                error="Nao captei com precisao.",
            )
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error, "Nao captei com precisao.")

    def test_rescue_reuses_audio_file_and_model_and_cleans_up(self):
        calls = []
        handle = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        handle.close()
        preprocess = Mock(side_effect=lambda audio: audio)
        save = Mock(return_value=handle.name)
        get_model = Mock(return_value=_Model(calls))

        def resolve(text, **kwargs):
            self.assertTrue(os.path.exists(handle.name))
            rescued, _info = kwargs["transcribe_once"]("rescue prompt", 7, 7, False)
            return TranscriptionResolution(ok=True, text=rescued)

        try:
            result = self._transcribe(
                preprocess_audio=preprocess,
                save_temp_wav=save,
                get_model=get_model,
                resolve_transcription_text=resolve,
            )
            self.assertTrue(result.ok)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][0], calls[1][0])
            self.assertEqual(calls[1][1]["initial_prompt"], "rescue prompt")
            preprocess.assert_called_once()
            save.assert_called_once()
            get_model.assert_called_once()
            self.assertFalse(os.path.exists(handle.name))
        finally:
            if os.path.exists(handle.name):
                os.remove(handle.name)

    def test_model_failure_still_removes_audio_file(self):
        handle = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        handle.close()
        try:
            result = self._transcribe(
                save_temp_wav=lambda audio: handle.name,
                get_model=Mock(side_effect=RuntimeError("model unavailable")),
            )
            self.assertFalse(result.ok)
            self.assertFalse(os.path.exists(handle.name))
        finally:
            if os.path.exists(handle.name):
                os.remove(handle.name)

    def _transcribe(self, **overrides):
        calls = overrides.pop("calls", [])
        save_temp_wav = overrides.pop("save_temp_wav", lambda _audio: "")
        params = {
            "audio": np.array([0.2], dtype=np.float32),
            "model_size": "command",
            "prompt": "command prompt",
            "beam_size": 5,
            "best_of": 5,
            "vad_filter": True,
            "preprocess": True,
            "config": WhisperTranscriptionConfig(
                command_model_size="command",
                command_prompt="command prompt",
                command_rescue_prompt="rescue prompt",
            ),
            "audio_has_signal": lambda _audio: True,
            "preprocess_audio": lambda audio: audio,
            "save_temp_wav": save_temp_wav,
            "get_model": lambda _model_size: _Model(calls),
            "resolve_transcription_text": lambda text, **_kwargs: TranscriptionResolution(ok=True, text=text),
            "is_prompt_hallucination": lambda _text: False,
            "should_retry_command_transcription": lambda _text: False,
            "command_transcription_score": lambda _text: 0.0,
        }
        params.update(overrides)
        return transcribe_audio(**params)


if __name__ == "__main__":
    unittest.main()
