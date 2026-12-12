import unittest
from unittest.mock import Mock, patch

from cardiffwaste import EmptyMatches, address_search


class AddressSearchTests(unittest.TestCase):
    @patch("cardiffwaste.cardiffwaste._get_api_session")
    def test_returns_uprn_matches_from_current_response(self, get_api_session):
        client = Mock()
        response = Mock(status_code=200)
        response.json.return_value = {
            "results": [
                {
                    "uprn": 100100033570,
                    "address": "1 King George V Drive West, Heath, Cardiff, CF14 4ED",
                }
            ]
        }
        client.request.return_value = response
        get_api_session.return_value = (client, "verification-token")

        matches = address_search("1 CF14 4ED")

        self.assertEqual(
            matches,
            {100100033570: "1 King George V Drive West, Heath, Cardiff, CF14 4ED"},
        )
        request = client.request.call_args
        self.assertEqual(
            request.kwargs["json"],
            {
                "query": "1 CF14 4ED",
                "language": "en-GB",
                "purpose": "WasteCalendar",
            },
        )
        self.assertEqual(
            request.kwargs["headers"]["VerificationToken"], "verification-token"
        )
        client.close.assert_called_once_with()

    @patch("cardiffwaste.cardiffwaste._get_api_session")
    def test_raises_empty_matches_for_empty_results(self, get_api_session):
        client = Mock()
        response = Mock(status_code=200)
        response.json.return_value = {"results": []}
        client.request.return_value = response
        get_api_session.return_value = (client, "verification-token")

        with self.assertRaises(EmptyMatches):
            address_search("no such Cardiff address")

        client.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
