import json
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

REQUIRED_SECRET_FIELDS = ("access_key_id", "secret_access_key")
SECONDS_PER_DAY = 86400


@dataclass(frozen=True)
class SourceCredentials:
    access_key_id: str
    secret_access_key: str
    saved_at: Optional[datetime] = None

    def __repr__(self) -> str:
        return "SourceCredentials(redacted)"

    @classmethod
    def load(cls, secrets_client, secret_name: str) -> "SourceCredentials":
        response = secrets_client.get_secret_value(SecretId=secret_name)
        secret_text = response.get("SecretString")
        if not secret_text:
            raise RuntimeError(
                f"Secret '{secret_name}' has no value. Set it to JSON with access_key_id and secret_access_key."
            )
        try:
            secret = json.loads(secret_text)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Secret '{secret_name}' is not valid JSON. Use keys access_key_id and secret_access_key."
            ) from error
        missing_fields = [name for name in REQUIRED_SECRET_FIELDS if not secret.get(name)]
        if missing_fields:
            raise RuntimeError(f"Secret '{secret_name}' is missing: {', '.join(missing_fields)}.")
        return cls(secret["access_key_id"], secret["secret_access_key"], response.get("CreatedDate"))

    def age_days(self, now: datetime) -> Optional[float]:
        if self.saved_at is None:
            return None
        return (now - self.saved_at).total_seconds() / SECONDS_PER_DAY
