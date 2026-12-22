"""El modelo solo clasifica: nunca redacta instrucciones ni nombra botones."""

import json

from cota.modules.reports.public import local_model, local_post
from cota.shared.ports import require

NONE = "ninguno"


def choose(question, screen, previous, topics):
    """Identificador del tema que responde, o None si la guía no lo cubre."""
    ids = [topic.id for topic in topics]
    catalog = "\n".join(f"{topic.id}: {topic.title}" for topic in topics)
    prompt = (
        f"Temas de la guía:\n{catalog}\n\nPantalla actual: {screen}\n"
        + (f"Preguntas anteriores: {json.dumps(previous, ensure_ascii=False)}\n" if previous else "")
        + f"Pregunta: {json.dumps(question, ensure_ascii=False)}"
    )
    try:
        result = local_post(
            "http://127.0.0.1:1234/v1/chat/completions",
            {
                "model": local_model(),
                "messages": [
                    {
                        "role": "system",
                        "content": "Eliges el tema de la guía de una aplicación de inspección de fachadas "
                        f"que responde la pregunta del usuario. Si ninguno la responde, elige '{NONE}'.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0,
                "max_tokens": 60,
                "reasoning_effort": "none",
                "ttl": 60,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "tema",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["tema"],
                            "properties": {"tema": {"type": "string", "enum": [*ids, NONE]}},
                        },
                    },
                },
            },
            timeout=45,
        )
        chosen = json.loads(result["choices"][0]["message"]["content"])["tema"]
    except Exception:
        # Modelo cerrado, lento o con respuesta inválida: la web usa su propia guía.
        require(False, 503, "La IA local no responde.")
    return chosen if chosen in ids else None
