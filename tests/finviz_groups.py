import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import market_groups


SAMPLE_GROUPS_HTML = """
<html><body><script>
window.FinvizInitGroupsPerformance([
  {"ticker":"semiconductors","label":"Semiconductors","screenerUrl":"screener.ashx?v=111&f=ind_semiconductors","perfT":1.2,"perfW":3.4,"perfM":8.1,"perfQ":15.2,"perfH":22.0,"perfY":40.5,"perfYtd":18.7},
  {"ticker":"softwareinfrastructure","label":"Software \\u0026 Infrastructure","screenerUrl":"screener.ashx?v=111&f=ind_softwareinfrastructure","perfT":-0.5,"perfW":1.1,"perfM":4.0,"perfQ":9.0,"perfH":12.0,"perfY":20.0,"perfYtd":10.2}
]);
</script></body></html>
"""

SAMPLE_QUOTE_HTML = """
<html><body>
<div>
  <a href="#">Peers</a>:
  <a href="quote.ashx?t=CIEN">CIEN</a>
  <a href="quote.ashx?t=LITE">LITE</a>
  <a href="quote.ashx?t=AAOI">AAOI</a>
  |&nbsp;
  <a href="#">Held by</a>:
  <a href="quote.ashx?t=SMH">SMH</a>
  <a href="quote.ashx?t=XLK">XLK</a>
</div>
<table>
  <tr><td>Short Float</td><td>12.50%</td><td>ATR (14)</td><td>4.25</td></tr>
  <tr><td>52W High</td><td>120.50</td><td>Perf YTD</td><td>+34.20%</td></tr>
  <tr><td>Avg Volume</td><td>2.45M</td><td>Volume</td><td>1,850,000</td><td>Perf Week</td><td>5.10%</td></tr>
  <tr><td>Price</td><td>115.00</td><td>Change</td><td>+2.15%</td></tr>
</table>
<script id="fa-init-data-0" type="application/json">
{
  "annual": {
    "values": [
      [{"name": "2024", "value": 1.25}, {"name": "2025", "value": 2.40}],
      [{"name": "2024", "value": 310.5}, {"name": "2025", "value": 490.2}]
    ]
  },
  "quarterly": {
    "values": [
      [{"name": "Q1 25", "value": 0.45}, {"name": "Q2 25", "value": 0.62, "isOutlined": true}],
      [{"name": "Q1 25", "value": 110.0}, {"name": "Q2 25", "value": 135.5}]
    ]
  }
}
</script>
</body></html>
"""


class TestMarketGroupsParsing(unittest.TestCase):
    def setUp(self):
        market_groups.clear_market_groups_cache()

    def test_parse_finviz_groups_html(self):
        rows = market_groups.parse_finviz_groups_html(SAMPLE_GROUPS_HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["label"], "Semiconductors")
        self.assertEqual(rows[0]["ytd"], 18.7)
        self.assertEqual(rows[1]["label"], "Software & Infrastructure")
        self.assertEqual(rows[1]["1d"], -0.5)

    def test_parse_group_from_href(self):
        peers = market_groups.parse_group_from_href(SAMPLE_QUOTE_HTML, "Peers")
        etfs = market_groups.parse_group_from_href(SAMPLE_QUOTE_HTML, "Held by")
        self.assertEqual(peers, ["CIEN", "LITE", "AAOI"])
        self.assertEqual(etfs, ["SMH", "XLK"])

    def test_parse_finviz_quote_metrics_and_fundamentals(self):
        metrics = market_groups._parse_finviz_quote_metrics(SAMPLE_QUOTE_HTML)
        self.assertEqual(metrics["short_ratio"], "12.50%")
        self.assertEqual(metrics["atr"], "4.25")
        self.assertEqual(metrics["high_52w"], "120.50")
        self.assertEqual(metrics["perf_ytd"], "+34.20%")
        self.assertEqual(metrics["avg_volume"], "2.45M")
        self.assertEqual(metrics["price"], "115.00")
        self.assertEqual(metrics["change"], "+2.15%")
        self.assertEqual(len(metrics["gaap_eps_quarterly"]), 2)
        self.assertTrue(metrics["gaap_eps_quarterly"][1]["is_outlined"])
        self.assertEqual(metrics["sales_annual_mln"][1]["value"], 490.2)

    @patch.object(market_groups._HTTP_SESSION, "get")
    def test_fetch_finviz_relations_excludes_self_and_caches(self, mock_get):
        resp = MagicMock()
        resp.status_code = 200
        resp.text = SAMPLE_QUOTE_HTML
        resp.raise_for_status.return_value = None
        mock_get.return_value = resp

        first = market_groups.fetch_finviz_relations("AAOI")
        second = market_groups.fetch_finviz_relations("AAOI")

        self.assertTrue(first["ok"])
        self.assertEqual(first["peers"], ["CIEN", "LITE"])
        self.assertEqual(first["held_by_etfs"], ["SMH", "XLK"])
        self.assertEqual(first, second)
        self.assertEqual(mock_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()
