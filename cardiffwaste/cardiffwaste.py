"""A module to get waste collection details for addresses in Cardiff, UK."""
from __future__ import annotations

import datetime
import json
import logging
import re

import httpx
from getuseragent import UserAgent

from .const import (
    API_BEARER_TOKEN,
    API_ORIGIN,
    URL_COLLECTIONS,
    URL_SEARCH,
    URL_WASTE_PAGE,
)

_LOGGER = logging.getLogger(__name__)


def _get_api_session(user_agent) -> tuple[httpx.Client, str]:
    """Create an API client and retrieve the verification token used by the site."""

    try:
        response = httpx.get(
            URL_WASTE_PAGE,
            headers={"User-Agent": user_agent},
            timeout=120,
        )
        response.raise_for_status()
    except httpx.ConnectError as connection_error:
        _LOGGER.error("Unable to connect to %s", URL_WASTE_PAGE)
        raise ConnectionError(
            f"Unable to connect to {URL_WASTE_PAGE} with user agent {user_agent}"
        ) from connection_error
    except httpx.ReadTimeout as request_timed_out:
        _LOGGER.warning("Timed out requesting verification token")
        raise Timeout("Timed out requesting verification token") from request_timed_out

    match = re.search(
        r"window\.verificationToken\s*=\s*['\"]([^'\"]+)['\"]", response.text
    )
    if not match:
        _LOGGER.error("Unable to find verification token in %s", URL_WASTE_PAGE)
        raise DecodeFailed(
            f"Unable to find verification token in {URL_WASTE_PAGE}"
        )

    client = httpx.Client(timeout=120)
    return client, match.group(1)


def _api_headers(user_agent: str, verification_token: str) -> dict[str, str]:
    """Build the headers required by Cardiff's current API."""

    return {
        "Authorization": f"Bearer {API_BEARER_TOKEN}",
        "Content-Type": "application/json; charset=utf-8",
        "Origin": API_ORIGIN,
        "Referer": URL_WASTE_PAGE,
        "User-Agent": user_agent,
        "VerificationToken": verification_token,
    }


def _tidy_bins(collection: dict, week: dict) -> dict:
    """Generates a useful dictionary of bin collection details from raw response."""

    _LOGGER.debug(
        "Sorting %s bin with "
        "collection date: %s, "
        "collection type: %s and "
        "image %s",
        collection["type"],
        week["date"],
        collection["collectionType"],
        collection["imageUrl"],
    )

    sorted_bin: dict = {}
    sorted_bin["date"] = datetime.datetime.strptime(
        week["date"], "%Y-%m-%dT%H:%M:%S"
    ).date()
    sorted_bin["type"] = collection["collectionType"].lower()
    if sorted_bin["type"] == "standard":
        sorted_bin["type"] = "scheduled"
    elif sorted_bin["type"] == "moved":
        sorted_bin["type"] = "rescheduled"
    sorted_bin["image"] = collection["imageUrl"]
    sorted_bin["last_update_utc"] = datetime.datetime.utcnow()
    return sorted_bin


def address_search(search_term: str) -> dict[int, str]:
    """Helper to return UPRN matches from a partial address."""

    user_agent = UserAgent("desktop").Random()

    _LOGGER.debug("Setting fake user agent to %s for address search", user_agent)

    client, verification_token = _get_api_session(user_agent)
    headers = _api_headers(user_agent, verification_token)
    payload = {
        "query": search_term,
        "language": "en-GB",
        "purpose": "WasteCalendar",
    }

    _LOGGER.debug("Searching for address %s", search_term)
    try:
        response = client.request(
            "POST",
            URL_SEARCH,
            headers=headers,
            json=payload,
        )
        _LOGGER.debug("Completed search with status code: %d", response.status_code)
    except httpx.ReadTimeout as search_timed_out:
        _LOGGER.warning("Timed out searching for address %s", search_term)
        raise Timeout(
            f"Timed out searching for address {search_term}"
        ) from search_timed_out
    finally:
        client.close()

    if response.status_code == 204:
        raise EmptyMatches(message=f"No matches for {search_term}")

    response.raise_for_status()
    try:
        results = response.json()["results"]
        matches = {address["uprn"]: address["address"] for address in results}
    except (KeyError, TypeError, json.JSONDecodeError) as response_error:
        _LOGGER.error("Unable to decode address search response")
        raise DecodeFailed("Unable to decode address search response") from response_error

    if not matches:
        raise EmptyMatches(message=f"No matches for {search_term}")

    _LOGGER.debug("Found %d matches", len(matches))

    return matches


class WasteCollections:
    """Get and store details of waste collections."""

    def __init__(self, uprn: int | str) -> None:
        """Initiate getter parameters."""

        self.uprn: int = int(uprn) if isinstance(uprn, str) else uprn
        self._user_agent: str = UserAgent("desktop").Random()
        _LOGGER.debug("Setting fake user agent to: %s", self._user_agent)
        self._bin_store: dict[str, dict] = {}
        self._verification_token: str = ""

    def _get_api_client(self) -> httpx.Client:
        """Create an API client and store the current verification token."""

        client, self._verification_token = _get_api_session(self._user_agent)
        return client

    def get_raw_collections(self) -> dict:
        """Get all known collections from API and do minimal tidying."""

        client = self._get_api_client()
        headers = _api_headers(self._user_agent, self._verification_token)
        payload = {
            "systemReference": "web",
            "language": "eng",
            "uprn": self.uprn,
            "includecancelled": True,
        }
        _LOGGER.debug("Attempting to get collection data")
        try:
            response = client.request(
                "POST",
                URL_COLLECTIONS,
                headers=headers,
                json=payload,
            )
        except httpx.ReadTimeout as err:
            raise Timeout(message="Timed out reading response") from err
        finally:
            client.close()

        _LOGGER.debug(
            "Completed collection data request with status code: %d",
            response.status_code,
        )
        if response.status_code != 200:
            return {"collections": [], "response_code": response.status_code}

        try:
            collections = response.json()["collectionWeeks"]
        except (KeyError, TypeError, json.JSONDecodeError) as response_error:
            _LOGGER.error("Unable to decode waste collection response")
            raise DecodeFailed("Unable to decode waste collection response") from response_error
        return {"collections": collections, "response_code": response.status_code}

    def check_valid_uprn(self) -> bool:
        """Helper to check if UPRN returns valid data."""

        client = self._get_api_client()
        headers = _api_headers(self._user_agent, self._verification_token)
        payload = {
            "systemReference": "web",
            "language": "eng",
            "uprn": self.uprn,
            "includecancelled": True,
        }

        _LOGGER.debug("Attempting validation check")

        try:
            response = client.request(
                "POST",
                URL_COLLECTIONS,
                headers=headers,
                json=payload,
            )
        finally:
            client.close()

        _LOGGER.debug(
            "Completed validation check with status code: %d", response.status_code
        )

        return bool(response.status_code == 200 and "collectionWeeks" in response.text)

    def get_next_collections(self) -> dict:
        """Get collection details and return in."""

        _LOGGER.debug("Starting sorting bins")

        next_collections = {}
        try:
            response = self.get_raw_collections()
        except Timeout as err:
            _LOGGER.warning(
                "Timed out getting collection data with error: %s, "
                "using stored data,",
                err,
            )
            if self._bin_store:
                _LOGGER.warning("Using stored collection data")
                return self._bin_store
            else:
                raise Timeout(message="Timed out getting collection data") from err

        if response["response_code"] == 200:
            for week in response["collections"]:
                for collection in week["bins"]:
                    if not next_collections.get(collection["type"].lower()):
                        _LOGGER.debug(
                            "Adding next %s collection to output", collection["type"]
                        )
                        next_collections[collection["type"].lower()] = _tidy_bins(
                            collection, week
                        )
                    else:
                        _LOGGER.debug(
                            "Not adding %s collection to output as "
                            "type is already present",
                            collection["type"],
                        )
        elif self._bin_store:
            _LOGGER.warning(
                "Received response code %d, using stored data",
                response["response_code"],
            )
            return self._bin_store

        else:
            _LOGGER.warning(
                "Received response code %d, no stored data to return",
                response["response_code"],
            )
            raise ConnectionError(
                message=f"Received code {response['response_code']}, "
                "no stored data to return"
            )

        _LOGGER.debug("Completed sorting bins")

        self._bin_store = next_collections

        return next_collections


class EmptyMatches(Warning):
    """A warning to raise in case of no search matches."""

    def __init__(self, message="No matches found"):
        super().__init__(message)


class Timeout(Exception):
    """A class to report a timeout issue."""

    def __init__(self, message="Timed out searching address"):
        super().__init__(message)


class DecodeFailed(Exception):
    """A class to report a timeout issue."""

    def __init__(self, message="Failed to decode JSON"):
        super().__init__(message)


class ConnectionError(Exception):
    """A class to report a connection issue."""

    def __init__(self, message="Failed to connect to API"):
        super().__init__(message)
