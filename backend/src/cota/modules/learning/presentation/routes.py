from fastapi import APIRouter
from ml.datasets.fetch import DATA
from ml.inference.registry import available

from cota.modules.inspections.public import access
from cota.shared.context import Roles

router = APIRouter()


@router.get("/models/available")
def models(roles: Roles):
    access(roles)
    return available(DATA)
