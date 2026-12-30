# tap-arbeidsplassen

`tap-arbeidsplassen` is a Singer tap for arbeidsplassen.

Built with the [Meltano Tap SDK](https://sdk.meltano.com) for Singer Taps.

<!--

Developer TODO: Update the below as needed to correctly describe the install procedure. For instance, if you do not have a PyPi repo, or if you want users to directly install from your git repo, you can modify this step as appropriate.

## Installation

Install from PyPi:

```bash
pipx install tap-arbeidsplassen
```

Install from GitHub:

```bash
pipx install git+https://github.com/ORG_NAME/tap-arbeidsplassen.git@main
```

-->

## Configuration

### Accepted Config Options

<!--
Developer TODO: Provide a list of config options accepted by the tap.

This section can be created by copy-pasting the CLI output from:

```
tap-arbeidsplassen --about --format=markdown
```
-->

A full list of supported settings and capabilities for this
tap is available by running:

```bash
tap-arbeidsplassen --about
```

### Configure using environment variables

This Singer tap will automatically import any environment variables within the working directory's
`.env` if the `--config=ENV` is provided, such that config values will be considered if a matching
environment variable is set either in the terminal context or in the `.env` file.

### Source Authentication and Authorization

The tap reads from the [NAV Job Vacancy Feed](https://navikt.github.io/pam-stilling-feed/)
(`https://pam-stilling-feed.nav.no`). All requests require a signed JWT passed as a
Bearer token in the `auth_token` setting. A rotating public token for experiments is
available at <https://pam-stilling-feed.nav.no/api/publicToken>; for production use,
register as a consumer by contacting nav.team.arbeidsplassen@nav.no.

The `ads` stream pages through `/api/v1/feed` and fetches the full FeedAd document for
every feed item via the item's `url` (`/api/v1/feedentry/{uuid}`). The first page
request sends an `If-Modified-Since` header built from the state bookmark, or from
`start_date` when no bookmark exists. Ads that NAV has stopped are masked and emitted
without `ad_content`; they are still emitted with their `uuid`, `status` and
`sistEndret`. Personal data in ad descriptions (person names, email addresses, long
number sequences) is anonymized before records are emitted.

## Usage

You can easily run `tap-arbeidsplassen` by itself or in a pipeline using [Meltano](https://meltano.com/).

### Executing the Tap Directly

```bash
tap-arbeidsplassen --version
tap-arbeidsplassen --help
tap-arbeidsplassen --config CONFIG --discover > ./catalog.json
```

## Developer Resources

Follow these instructions to contribute to this project.

### Initialize your Development Environment

```bash
pipx install poetry
poetry install
```

### Create and Run Tests

Create tests within the `tests` subfolder and
  then run:

```bash
poetry run pytest
```

You can also test the `tap-arbeidsplassen` CLI interface directly using `poetry run`:

```bash
poetry run tap-arbeidsplassen --help
```

### Testing with [Meltano](https://www.meltano.com)

_**Note:** This tap will work in any Singer environment and does not require Meltano.
Examples here are for convenience and to streamline end-to-end orchestration scenarios._

<!--
Developer TODO:
Your project comes with a custom `meltano.yml` project file already created. Open the `meltano.yml` and follow any "TODO" items listed in
the file.
-->

Next, install Meltano (if you haven't already) and any needed plugins:

```bash
# Install meltano
pipx install meltano
# Initialize meltano within this directory
cd tap-arbeidsplassen
meltano install
```

Now you can test and orchestrate using Meltano:

```bash
# Test invocation:
meltano invoke tap-arbeidsplassen --version
# OR run a test `elt` pipeline:
meltano run tap-arbeidsplassen target-jsonl
```

### SDK Dev Guide

See the [dev guide](https://sdk.meltano.com/en/latest/dev_guide.html) for more instructions on how to use the SDK to
develop your own taps and targets.
