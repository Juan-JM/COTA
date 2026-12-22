from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from pathlib import Path
import json, secrets
from cota.shared.ports import Error

hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex(16))


def matches(encoded, password):
    try:
        return hasher.verify(encoded or dummy, password)
    except VerificationError:
        return False


class Mailbox:
    def __init__(self, root: Path):
        self.path = root / "mail"

    def send(self, email, purpose, token):
        try:
            self.path.mkdir(exist_ok=True, parents=True)
            with (self.path / (secrets.token_hex(16) + ".json")).open("x", encoding="utf8") as f:
                json.dump(dict(recipient=email, purpose=purpose, code=token), f)
        except OSError:
            raise Error(503, "El buzón no está disponible.") from None
