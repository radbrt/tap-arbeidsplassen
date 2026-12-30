"""Stream type classes for tap-arbeidsplassen."""

from __future__ import annotations

import typing as t

from singer_sdk import typing as th  # JSON Schema typing helpers

from tap_arbeidsplassen.client import ArbeidsplassenStream


class AdsStream(ArbeidsplassenStream):
    """Fetch every ad (FeedAd) from the NAV Job Vacancy Feed.

    Pages through ``/api/v1/feed`` and fetches the full ad document for each
    feed item, so each record is a FeedAd as returned by
    ``/api/v1/feedentry/{uuid}``. Ads that have been stopped are masked by NAV
    and come back without ``ad_content``; they are still emitted.
    """

    name = "ads"
    path = "/api/v1/feed"
    primary_keys: t.ClassVar[list[str]] = ["uuid"]
    replication_key = "sistEndret"

    schema = th.PropertiesList(
        th.Property(
            "uuid",
            th.StringType,
            required=True,
            description="Unique identifier of the feed ad",
        ),
        th.Property(
            "status",
            th.StringType,
            required=True,
            description="Status of the ad: ACTIVE or INACTIVE",
        ),
        th.Property(
            "sistEndret",
            th.DateTimeType,
            required=True,
            description="ISO timestamp of the last change to the ad",
        ),
        th.Property(
            "ad_content",
            th.ObjectType(
                th.Property("uuid", th.StringType, description="Ad identifier"),
                th.Property(
                    "published",
                    th.DateTimeType,
                    description="When the ad was published",
                ),
                th.Property(
                    "expires",
                    th.DateTimeType,
                    description="When the ad expires",
                ),
                th.Property(
                    "updated",
                    th.DateTimeType,
                    description="When the ad was last updated",
                ),
                th.Property(
                    "workLocations",
                    th.ArrayType(
                        th.ObjectType(
                            th.Property("country", th.StringType),
                            th.Property("address", th.StringType),
                            th.Property("city", th.StringType),
                            th.Property("postalCode", th.StringType),
                            th.Property("county", th.StringType),
                            th.Property("municipal", th.StringType),
                        ),
                    ),
                    description="Work locations for the position",
                ),
                th.Property(
                    "contactList",
                    th.ArrayType(
                        th.ObjectType(
                            th.Property("name", th.StringType),
                            th.Property("email", th.StringType),
                            th.Property("phone", th.StringType),
                            th.Property("role", th.StringType),
                            th.Property("title", th.StringType),
                        ),
                    ),
                    description="Contact persons for the ad",
                ),
                th.Property("title", th.StringType, description="Ad heading"),
                th.Property("description", th.StringType, description="Ad text (HTML)"),
                th.Property("sourceurl", th.StringType, description="Ad source URL"),
                th.Property("source", th.StringType, description="Ad source"),
                th.Property(
                    "applicationUrl",
                    th.StringType,
                    description="Ad application URL",
                ),
                th.Property(
                    "applicationDue",
                    th.StringType,
                    description="Ad application due date",
                ),
                th.Property(
                    "occupationCategories",
                    th.ArrayType(
                        th.ObjectType(
                            th.Property("level1", th.StringType),
                            th.Property("level2", th.StringType),
                        ),
                    ),
                    description="Ad occupation categories",
                ),
                th.Property(
                    "categoryList",
                    th.ArrayType(
                        th.ObjectType(
                            th.Property("categoryType", th.StringType),
                            th.Property("code", th.StringType),
                            th.Property("name", th.StringType),
                            th.Property("description", th.StringType),
                            th.Property("score", th.NumberType),
                        ),
                    ),
                    description="Classified occupation categories (ESCO, STYRK08, ...)",
                ),
                th.Property("jobtitle", th.StringType, description="Ad job title"),
                th.Property("link", th.StringType, description="Link to the ad"),
                th.Property(
                    "employer",
                    th.ObjectType(
                        th.Property("name", th.StringType),
                        th.Property("orgnr", th.StringType),
                        th.Property("description", th.StringType),
                        th.Property("homepage", th.StringType),
                    ),
                    description="Employer information",
                ),
                th.Property(
                    "engagementtype",
                    th.StringType,
                    description="Ad engagement type",
                ),
                th.Property("extent", th.StringType, description="Work extent"),
                th.Property("starttime", th.StringType, description="Job start date"),
                th.Property(
                    "positioncount",
                    th.StringType,
                    description="Number of positions",
                ),
                th.Property("sector", th.StringType, description="Employment sector"),
            ),
            required=False,
            description=(
                "Full ad content. Absent for ads that NAV has stopped and masked."
            ),
        ),
    ).to_dict()
