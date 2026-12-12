"""Constants for the Cardiff Council waste API."""

from typing import Final

URL_WASTE_PAGE: Final[str] = (
    "https://app-cprd-webformsproxy-prd.azurewebsites.net/WASTE_wc"
)
API_ORIGIN: Final[str] = (
    "https://app-cprd-webformsproxy-prd.azurewebsites.net"
)
URL_COLLECTIONS: Final[str] = (
    "https://app-cprd-webformsproxy-prd.azurewebsites.net/api/"
    "WasteManagement/api/WasteCollection"
)
URL_SEARCH: Final[str] = (
    "https://app-cprd-webformsproxy-prd.azurewebsites.net/api/"
    "Gazetteer/api/Search/LLPG/Residential"
)
API_BEARER_TOKEN: Final[str] = "cardiff"
