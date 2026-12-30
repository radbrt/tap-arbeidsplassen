"""REST client handling, including ArbeidsplassenStream base class."""

from __future__ import annotations

import re
import typing as t
from datetime import datetime, timezone
from email.utils import format_datetime
from importlib import resources

import spacy

from singer_sdk.authenticators import BearerTokenAuthenticator
from singer_sdk.exceptions import FatalAPIError
from singer_sdk.helpers._compat import datetime_fromisoformat
from singer_sdk.helpers._typing import TypeConformanceLevel
from singer_sdk.pagination import BaseAPIPaginator
from singer_sdk.streams import RESTStream

if t.TYPE_CHECKING:
    import requests

    from singer_sdk.helpers.types import Context

# TODO: Delete this is if not using json files for schema definition
SCHEMAS_DIR = resources.files(__package__) / "schemas"

DEFAULT_START_DATE = "2024-01-01T00:00:00+00:00"


class FeedPaginator(BaseAPIPaginator):
    """Follow the feed's ``next_url`` links until the end of the feed is reached."""

    def __init__(self) -> None:
        super().__init__(None)

    def get_next(self, response: requests.Response) -> str | None:
        """Return the relative URL of the next feed page, or None at the end."""
        return response.json().get("next_url")


class ArbeidsplassenStream(RESTStream):
    """Base stream for the NAV Job Vacancy Feed (pam-stilling-feed) API."""

    # Feed pages hold their entries under "items".
    records_jsonpath = "$.items[*]"
    rest_method = "GET"
    TYPE_CONFORMANCE_LEVEL = TypeConformanceLevel.ROOT_ONLY
    is_sorted = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        model_dir = resources.files("tap_arbeidsplassen") / "nb_small"
        self.nlp = spacy.load(model_dir)

    @property
    def url_base(self) -> str:
        """Return the API URL root, configurable via tap settings."""
        return "https://pam-stilling-feed.nav.no"

    @property
    def authenticator(self) -> BearerTokenAuthenticator:
        """Return a new authenticator object.

        Returns:
            An authenticator instance.
        """
        return BearerTokenAuthenticator.create_for_stream(
            self,
            token=self.config.get("auth_token", ""),
        )

    @property
    def http_headers(self) -> dict:
        """Return the http headers needed.

        Returns:
            A dictionary of HTTP headers.
        """
        headers = dict(super().http_headers)
        headers["Accept"] = "application/json"
        return headers

    def get_new_paginator(self) -> FeedPaginator:
        """Return a paginator following the feed's ``next_url`` links."""
        return FeedPaginator()

    def get_start_cutoff(self, context: Context | None) -> datetime:
        """Return the point in time to read the feed from.

        Uses the state bookmark when present, otherwise the configured
        ``start_date`` (falling back to ``DEFAULT_START_DATE``).

        Args:
            context: Stream partition or context dictionary.

        Returns:
            A timezone-aware datetime.
        """
        start = self.get_starting_timestamp(context)
        if start is not None:
            return start
        start_date = self.config.get("start_date") or DEFAULT_START_DATE
        result = datetime_fromisoformat(start_date)
        return result if result.tzinfo else result.replace(tzinfo=timezone.utc)

    def prepare_request(
        self,
        context: Context | None,
        next_page_token: str | None,
    ) -> requests.PreparedRequest:
        """Prepare a request for a feed page.

        The pagination token is the relative ``next_url`` of the next feed page.
        Only the first page request carries an ``If-Modified-Since`` header (RFC-1123)
        so that the feed is read from the bookmark or ``start_date`` onwards.

        Args:
            context: Stream partition or context dictionary.
            next_page_token: Relative URL of the next feed page, if any.

        Returns:
            A prepared request object.
        """
        url = self.url_base + (next_page_token or self.path or "")
        headers = self.http_headers
        if next_page_token is None:
            cutoff = self.get_start_cutoff(context)
            headers = {
                **headers,
                "If-Modified-Since": format_datetime(
                    cutoff.astimezone(timezone.utc),
                    usegmt=True,
                ),
            }
        return self.build_prepared_request(
            method=self.rest_method,
            url=url,
            headers=headers,
        )

    def request_records(self, context: Context | None) -> t.Iterable[dict]:
        """Page through the feed and emit the full FeedAd for each feed item.

        Args:
            context: Stream partition or context dictionary.

        Yields:
            One FeedAd document per feed item.
        """
        decorated_request = self.request_decorator(self._request)
        for feed_item in super().request_records(context):
            feed_ad = self._fetch_feed_ad(feed_item, decorated_request, context)
            if feed_ad is not None:
                yield feed_ad

    def _fetch_feed_ad(
        self,
        feed_item: dict,
        decorated_request: t.Callable,
        context: Context | None,
    ) -> dict | None:
        """Fetch the full FeedAd document referenced by a feed item.

        Args:
            feed_item: A single item from a feed page.
            decorated_request: Backoff-wrapped request function.
            context: Stream partition or context dictionary.

        Returns:
            The FeedAd document, or None if the ad no longer exists.
        """
        ad_url = feed_item.get("url")
        if not ad_url:
            self.logger.warning(
                "Feed item %r has no url, skipping",
                feed_item.get("id"),
            )
            return None
        prepared_request = self.build_prepared_request(
            method="GET",
            url=self.url_base + ad_url,
            headers=self.http_headers,
        )
        try:
            response = decorated_request(prepared_request, context)
        except FatalAPIError as ex:
            # An ad can be removed after its feed page was generated. Skip missing
            # ads instead of aborting the sync; other errors (e.g. 401) still fail.
            if str(ex).startswith("404 "):
                self.logger.warning("Feed ad %s no longer exists, skipping", ad_url)
                return None
            raise
        return response.json()

    def post_process(
        self,
        row: dict,
        context: Context | None = None,  # noqa: ARG002
    ) -> dict | None:
        """Anonymize personal data in the ad description.

        Args:
            row: An individual record from the stream.
            context: The stream context.

        Returns:
            The updated record dictionary, or ``None`` to skip the record.
        """
        ad_content = row.get("ad_content")
        if ad_content and ad_content.get("description"):
            ad_content["description"] = self._anonymize_text(
                ad_content["description"],
            )
        return row

    def _anonymize_text(self, text: str) -> str:
        """Replace person names, email addresses and long numbers with placeholders.

        Args:
            text: The raw ad description.

        Returns:
            The anonymized text.
        """
        doc = self.nlp(text)
        # Replace PER entities with N.N., in reverse order to keep offsets valid
        for ent in reversed(doc.ents):
            if ent.label_ == "PER":
                text = text[: ent.start_char] + "N.N." + text[ent.end_char :]
        # Replace email addresses with N.N.
        text = re.sub(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            "N.N.",
            text,
        )
        # Replace strings of numbers longer than 3 with X
        text = re.sub(r"\d{4,}", "X", text)
        return text
