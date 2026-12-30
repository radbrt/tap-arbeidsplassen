"""arbeidsplassen tap class."""

from __future__ import annotations

from singer_sdk import Tap
from singer_sdk import typing as th  # JSON schema typing helpers

# TODO: Import your custom stream types here:
from tap_arbeidsplassen import streams


class Taparbeidsplassen(Tap):
    """arbeidsplassen tap class."""

    name = "tap-arbeidsplassen"

    # TODO: Update this section with the actual config values you expect:
    config_jsonschema = th.PropertiesList(
        th.Property(
            "auth_token",
            th.StringType,
            required=True,
            secret=True,  # Flag config as protected.
            description="The token to authenticate against the API service",
        ),
        th.Property(
            "start_date",
            th.StringType,
            required=False,
            description=(
                "The date/time to read the feed from (ISO 8601). Sent to the API "
                "as an If-Modified-Since header. The state bookmark takes "
                "precedence when it is more recent."
            ),
            default="2024-01-01T00:00:00Z",
        ),
    ).to_dict()

    def discover_streams(self) -> list[streams.AdsStream]:
        """Return a list of discovered streams.

        Returns:
            A list of discovered streams.
        """
        return [
            streams.AdsStream(self)
        ]


if __name__ == "__main__":
    Taparbeidsplassen.cli()
