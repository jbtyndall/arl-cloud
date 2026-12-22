"""Loads the partner's access key from Secrets Manager."""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class PartnerCredentials:
    """The partner's IAM user access key. Never log or print an instance of this class.

    Attributes:
        access_key_id: Access key ID.
        secret_access_key: Secret access key.
        created: When this value was saved in Secrets Manager, or None if unknown. This is when Nimbus installed the
            key, so it is a close measure of the key's age.
    """

    access_key_id: str
    secret_access_key: str
    created: Optional[datetime] = None

    def __repr__(self) -> str:
        """Hide the secret if an instance is ever logged by accident.

        Returns:
            A string with no key material.
        """
        return "PartnerCredentials(redacted)"

    @classmethod
    def load(cls, secrets_client, secret_name: str) -> "PartnerCredentials":
        """Read the secret and validate its shape.

        The secret value must be JSON with the keys access_key_id and secret_access_key.

        Args:
            secrets_client: A boto3 Secrets Manager client.
            secret_name: Name or ARN of the secret.

        Returns:
            The credentials.

        Raises:
            RuntimeError: If the secret is empty, is not JSON, or is missing a key. The message never
                includes the secret value.
        """
        response = secrets_client.get_secret_value(SecretId=secret_name)
        raw = response.get("SecretString")
        if not raw:
            raise RuntimeError(
                f"Secret '{secret_name}' has no value. Set it to JSON with access_key_id and secret_access_key."
            )
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Secret '{secret_name}' is not valid JSON. Use keys access_key_id and secret_access_key."
            ) from error
        missing = [key for key in ("access_key_id", "secret_access_key") if not data.get(key)]
        if missing:
            raise RuntimeError(f"Secret '{secret_name}' is missing: {', '.join(missing)}.")
        return cls(
            access_key_id=data["access_key_id"],
            secret_access_key=data["secret_access_key"],
            created=response.get("CreatedDate"),
        )

    def age_days(self, now: datetime) -> Optional[float]:
        """Work out how old the saved key is.

        Args:
            now: The current time, with a time zone.

        Returns:
            The age in days, or None if the save date is not known.
        """
        if self.created is None:
            return None
        return (now - self.created).total_seconds() / 86400
