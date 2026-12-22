"""Redacción del análisis con un modelo local de LM Studio; nada sale del equipo."""

import json
import os
import re

from .text_providers import InvalidOutput, ProviderUnavailable, post

# Elegido al comparar tres modelos con hallazgos reales: el único sin añadir daños.
DEFAULT_MODEL = "google/gemma-4-e4b"
SYSTEM = (
    "Eres asistente de un inspector de fachadas. Redactas en español claro y profesional. "
    "Usa solo los datos entregados. No inventes causas, medidas, costos, plazos en días, normas ni "
    "daños que no estén en la lista. Son observaciones visuales: no des diagnósticos estructurales."
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["resumen", "acciones"],
    "properties": {
        "resumen": {"type": "string"},
        "acciones": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["tipo", "recomendacion"],
                "properties": {"tipo": {"type": "string"}, "recomendacion": {"type": "string"}},
            },
        },
    },
}


def model_name():
    return os.environ.get("COTA_LOCAL_TEXT_MODEL") or DEFAULT_MODEL


def write(context, facts, notes):
    """Devuelve el resumen y una recomendación por cada tipo de daño de `facts`."""
    prompt = (
        context
        + "\nHallazgos confirmados: "
        + json.dumps(facts, ensure_ascii=False)
        + ("\nObservaciones del inspector: " + notes if notes else "")
        + "\n\nEscribe: 'resumen' de 3 o 4 oraciones sobre el estado general y qué atender primero; "
        "y 'acciones': una por cada tipo de la lista, ordenadas de la más urgente a la menos urgente, "
        "con 'tipo' copiado exactamente y 'recomendacion' de 1 o 2 oraciones concretas basadas en su 'guia'."
    )
    try:
        result = post(
            "http://127.0.0.1:1234/v1/chat/completions",
            {
                "model": model_name(),
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 1800,
                "reasoning_effort": "none",
                # LM Studio descarga el modelo tras un minuto sin uso y libera la GPU.
                "ttl": 60,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "informe", "strict": True, "schema": SCHEMA},
                },
            },
            timeout=240,
        )
        data = json.loads(result["choices"][0]["message"]["content"])
        wanted = {item["tipo"] for item in facts}
        actions, seen = [], set()
        for action in data["acciones"]:
            # Un tipo que no está en la inspección no llega al inspector.
            if action["tipo"] in wanted - seen:
                seen.add(action["tipo"])
                actions.append(
                    {"tipo": action["tipo"], "recomendacion": str(action["recomendacion"]).strip()[:600]}
                )
        summary = re.sub(r"\s+", " ", str(data["resumen"])).strip()[:2000]
    except (OSError, TimeoutError) as error:
        raise ProviderUnavailable() from error
    except (ValueError, TypeError, KeyError, IndexError) as error:
        raise InvalidOutput() from error
    if not summary or not actions:
        raise InvalidOutput()
    return summary, actions
