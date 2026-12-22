"""Acceso al modelo local de texto para otros módulos."""

from .infrastructure.text_providers import post as local_post
from .infrastructure.writer import model_name as local_model

__all__ = ["local_model", "local_post"]
