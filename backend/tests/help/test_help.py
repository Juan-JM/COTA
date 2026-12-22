import json

from cota.modules.help import interpreter

BODY = {
    "question": "como mando a arreglar esto",
    "screen": "Inspección",
    "topics": [{"id": "order-new", "title": "¿Cómo creo una orden de mantenimiento?"}],
}


def test_model_only_picks_a_known_topic(user, monkeypatch):
    # Respuestas sintéticas: la prueba no depende de tener el modelo cargado.
    answers = iter(["order-new", "ninguno", "inventado"])

    def fake(url, payload, headers=None, timeout=15):
        return {"choices": [{"message": {"content": json.dumps({"tema": next(answers)})}}]}

    monkeypatch.setattr(interpreter, "local_post", fake)
    user.company()
    assert user.call("/help/interpret", BODY) == {"topic": "order-new"}
    assert user.call("/help/interpret", BODY) == {"topic": None}
    assert user.call("/help/interpret", BODY) == {"topic": None}


def test_without_model_or_session(user, monkeypatch):
    def down(*args, **kwargs):
        raise OSError()

    monkeypatch.setattr(interpreter, "local_post", down)
    user.company()
    user.call("/help/interpret", BODY, 503)
    user.client.cookies.clear()
    user.call("/help/interpret", BODY, 401)


def test_speech_uses_the_local_voice_or_says_it_is_missing(user, monkeypatch, tmp_path):
    monkeypatch.setenv("COTA_VOICE_DIR", str(tmp_path))
    user.call("/help/speech", {"text": "Frase sin voz instalada."}, 503)
    user.call("/help/speech", {"text": "x" * 601}, 422)
