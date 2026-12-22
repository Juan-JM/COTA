"""Proceso aparte con la voz cargada: lee una frase por línea y devuelve un WAV."""

import io
import json
import sys
import wave

from piper import PiperVoice

voice = PiperVoice.load(sys.argv[1])
output = sys.stdout.buffer
for line in sys.stdin.buffer:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(voice.config.sample_rate)
        for chunk in voice.synthesize(json.loads(line)):
            audio.writeframes(chunk.audio_int16_bytes)
    data = buffer.getvalue()
    output.write(len(data).to_bytes(4, "big") + data)
    output.flush()
