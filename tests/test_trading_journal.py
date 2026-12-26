import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as journal_app
import finviz_calendar
import ibkr
import script as impact_script
import sector_etf_map
import v3_import_ibkr_trades as v3_imp


class TestSectorEtfMap(unittest.TestCase):
    def test_case_insensitive_and_yahoo_aliases(self):
        self.assertEqual(sector_etf_map.get_etf_for_sector("Technology"), "XLK")
        self.assertEqual(sector_etf_map.get_etf_for_sector("healthcare"), "XLV")
        self.assertEqual(sector_etf_map.get_etf_for_sector("Financial Services"), "XLF")
        self.assertEqual(sector_etf_map.get_etf_for_sector("Basic Materials"), "XLB")
        self.assertEqual(sector_etf_map.get_etf_for_sector("Consumer Defensive"), "XLP")
        self.assertIsNone(sector_etf_map.get_etf_for_sector("Unknown"))
        self.assertIsNone(sector_etf_map.get_etf_for_sector(None))


class TestFinvizCalendar(unittest.TestCase):
    def setUp(self):
        finviz_calendar.clear_calendar_cache()

    def test_parse_filter_group(self):
        raw = {
            "data": {
                "entries": [
                    {"calendarId": 1, "event": "CPI YoY", "date": "2026-07-15T08:30:00-04:00", "importance": 3},
                    {"calendarId": 2, "event": "MBA Apps", "date": "2026-07-15T07:00:00-04:00", "importance": 1},
                    {"calendarId": 3, "event": "FOMC Rate", "date": "2026-07-16T14:00:00Z", "importance": 3},
                ]
            }
        }
        entries = finviz_calendar.parse_entries(raw)
        self.assertEqual(len(entries), 3)
        high = finviz_calendar.filter_by_importance(entries, 3)
        self.assertEqual(len(high), 2)
        grouped = finviz_calendar.group_by_date(high)
        self.assertEqual(list(grouped.keys()), [date(2026, 7, 15), date(2026, 7, 16)])

    @patch("finviz_calendar.requests.get")
    def test_calendar_cache_and_stale_fallback(self, mock_get):
        payload = {"data": {"entries": [{"event": "NFP", "date": "2026-08-07T08:30:00-04:00", "importance": 3}]}}
        resp = MagicMock()
        resp.text = f'<script id="route-init-data" type="application/json">{json.dumps(payload)}</script>'
        resp.raise_for_status.return_value = None
        mock_get.return_value = resp

        first = finviz_calendar.get_high_importance_days()
        second = finviz_calendar.get_high_importance_days()
        self.assertEqual(len(first), 1)
        self.assertEqual(first, second)
        self.assertEqual(mock_get.call_count, 1)

        # Force network error on refresh -> stale cache returned
        mock_get.side_effect = RuntimeError("timeout")
        fallback = finviz_calendar.fetch_calendar_data(force_refresh=True)
        self.assertEqual(fallback, payload)


class TestIbkrModule(unittest.TestCase):
    def test_close_only_token_matching_avoids_false_positives(self):
        self.assertTrue(ibkr._is_close_only_execution({"openCloseIndicator": "C"}))
        self.assertTrue(ibkr._is_close_only_execution({"openCloseIndicator": "C;P"}))
        self.assertTrue(ibkr._is_close_only_execution({"openCloseIndicator": "CLOSE"}))
        self.assertFalse(ibkr._is_close_only_execution({"openCloseIndicator": "O"}))
        self.assertFalse(ibkr._is_close_only_execution({"openCloseIndicator": "CASH"}))
        self.assertFalse(ibkr._is_close_only_execution({"openCloseIndicator": "CANCEL"}))

    def test_parse_and_match_round_trips(self):
        xml = """
        <FlexQueryResponse>
          <Trade symbol="NVDA" assetCategory="STK" dateTime="20260501;093500" quantity="10" tradePrice="100" buySell="BUY" ibCommission="-1.0" openCloseIndicator="O" ibExecID="e1" />
          <Trade symbol="NVDA" assetCategory="STK" dateTime="20260502;150000" quantity="10" tradePrice="110" buySell="SELL" ibCommission="-1.0" openCloseIndicator="C" ibExecID="e2" />
          <Trade symbol="ORPHAN" assetCategory="STK" dateTime="20260502;150500" quantity="5" tradePrice="50" buySell="SELL" ibCommission="-0.5" openCloseIndicator="C" ibExecID="e3" />
        </FlexQueryResponse>
        """
        execs = ibkr.parse_executions(xml)
        closed, still_open, skipped = ibkr.match_round_trips(execs)
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["ticker"], "NVDA")
        self.assertEqual(closed[0]["direction"], "long")
        self.assertEqual(closed[0]["fees"], 2.0)
        self.assertEqual(len(still_open), 0)
        self.assertEqual(skipped, {"ORPHAN"})


class TestV3Importer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test_v3.db")
        v3_imp.init_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_close_does_not_double_count_entry_commission(self):
        # Step 1: Import open buy fill ($1.50 entry commission)
        open_fills = [
            {"symbol": "AAPL", "datetime": "202605010935", "quantity": 10.0, "trade_price": 200.0, "ib_commission": 1.50},
        ]
        closed1, open1 = v3_imp.build_trade_rows(open_fills)
        v3_imp.insert_trades(self.db_path, open1)

        # Step 2: Later statement has both buy ($1.50) and sell ($1.25) -> total comm = $2.75
        both_fills = open_fills + [
            {"symbol": "AAPL", "datetime": "202605021500", "quantity": -10.0, "trade_price": 210.0, "ib_commission": 1.25},
        ]
        closed2, open2 = v3_imp.build_trade_rows(both_fills)
        v3_imp.insert_trades(self.db_path, v3_imp.aggregate_closed_trades(closed2))

        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT quantity, exit_price, ib_commission, direction FROM trades").fetchone()
        self.assertEqual(row, (10.0, 210.0, 2.75, "long"))

    def test_short_trade_and_position_flip(self):
        fills = [
            {"symbol": "TSLA", "datetime": "202605010935", "quantity": -10.0, "trade_price": 300.0, "ib_commission": 1.0},
            {"symbol": "TSLA", "datetime": "202605021000", "quantity": 15.0, "trade_price": 280.0, "ib_commission": 1.5},
        ]
        closed, open_rows = v3_imp.build_trade_rows(fills)
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["direction"], "short")
        self.assertEqual(closed[0]["quantity"], 10.0)
        self.assertEqual(closed[0]["ib_commission"], 2.0)  # 1.0 entry + (10/15)*1.5 exit
        self.assertEqual(len(open_rows), 1)
        self.assertEqual(open_rows[0]["direction"], "long")
        self.assertEqual(open_rows[0]["quantity"], 5.0)
        self.assertEqual(open_rows[0]["ib_commission"], 0.5)

    def test_parse_trades_xml_supports_trade_confirm_buysell(self):
        xml = """
        <FlexQueryResponse>
          <TradeConfirm symbol="MSFT" dateTime="20260510;101500" quantity="5" price="400" buySell="BUY" commission="-0.8" />
          <TradeConfirm symbol="MSFT" dateTime="20260511;143000" quantity="5" price="420" buySell="SELL" commission="-0.8" />
        </FlexQueryResponse>
        """
        rows = v3_imp.parse_trades_xml(xml)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["quantity"], 5.0)
        self.assertEqual(rows[1]["quantity"], -5.0)
        closed, open_rows = v3_imp.build_trade_rows(rows)
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["direction"], "long")
        self.assertEqual(len(open_rows), 0)

    def test_direction_aware_aggregation(self):
        rows = [
            {"symbol": "SPY", "direction": "long", "entry_datetime": "202605010930", "exit_datetime": "202605011000", "entry_price": 500, "exit_price": 505, "quantity": 1, "ib_commission": 0.5},
            {"symbol": "SPY", "direction": "short", "entry_datetime": "202605010930", "exit_datetime": "202605011000", "entry_price": 505, "exit_price": 500, "quantity": 1, "ib_commission": 0.5},
        ]
        agg = v3_imp.aggregate_closed_trades(rows)
        self.assertEqual(len(agg), 2)


class TestFlaskAppIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test_journal_v3.db")
        self.notes_dir = os.path.join(self.tmp.name, "obsidian_notes")
        os.makedirs(self.notes_dir, exist_ok=True)

        self._orig_db = journal_app.V3_DB_PATH
        self._orig_notes = journal_app.OBSIDIAN_NOTES_DIR
        journal_app.V3_DB_PATH = self.db_path
        journal_app.OBSIDIAN_NOTES_DIR = self.notes_dir
        journal_app.app.config["TESTING"] = True
        journal_app.init_db()

        # Seed: 1 winning long, 1 winning short, 1 open long
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO trades (symbol, entry_datetime, exit_datetime, entry_price, exit_price, quantity, ib_commission, direction)
                VALUES
                  ('NVDA', '202605010935', '202605031500', 100.0, 120.0, 10.0, 2.0, 'long'),
                  ('TSLA', '202605040935', '202605051500', 300.0, 270.0, 10.0, 2.0, 'short'),
                  ('AAPL', '202605060935', NULL, 200.0, NULL, 5.0, 1.0, 'long')
                """
            )
            conn.execute(
                "INSERT INTO interest_entries (entry_date, gross_interest, withholding, net_interest) VALUES ('2026-05-05', 50.0, 9.5, 40.5)"
            )
            conn.execute("UPDATE settings SET value = '25000' WHERE key = 'starting_capital'")
            conn.execute("UPDATE settings SET value = '1500' WHERE key = 'monthly_goal'")
            conn.commit()

        self.client = journal_app.app.test_client()

    def tearDown(self):
        journal_app.V3_DB_PATH = self._orig_db
        journal_app.OBSIDIAN_NOTES_DIR = self._orig_notes
        self.tmp.cleanup()

    @patch("app.get_high_importance_days", return_value=[])
    def test_dashboard_metrics_short_pnl_and_expectancy(self, _mock_cal):
        # Long PnL = (120-100)*10 - 2 = 198
        # Short PnL = (300-270)*10 - 2 = 298
        # Total trade PnL = 496; Cash interest = 40.5; Total PnL = 536.5
        # Trade expectancy = 496 / 2 = 248.0 (NOT 536.5 / 2 = 268.25!)
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("$248.0", html)
        self.assertIn("$536.5", html)
        self.assertIn("Open Positions (1)", html)
        self.assertIn("AAPL", html)
        self.assertNotIn("None%", html)

    def test_theme_toggle_preserves_all_user_settings(self):
        resp = self.client.post("/api/theme", json={"theme": "light"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json(), {"ok": True, "theme": "light"})

        with sqlite3.connect(self.db_path) as conn:
            settings = dict(conn.execute("SELECT key, value FROM settings").fetchall())
        self.assertEqual(settings["theme"], "light")
        self.assertEqual(settings["starting_capital"], "25000")
        self.assertEqual(settings["monthly_goal"], "1500")

    def test_settings_flex_credentials_keep_existing_token_when_blank(self):
        resp = self.client.post("/settings", data={
            "starting_capital": "30000",
            "monthly_goal": "2000",
            "daily_loss_limit_pct": "2",
            "max_trades_per_day": "5",
            "max_consecutive_losses": "3",
            "obsidian_export_present": "1",
            "obsidian_export_enabled": "on",
            "theme": "dark",
            "v3_ibkr_query_id": "999111",
            "v3_ibkr_token": "secret-token-abc",
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

        # Update query ID without re-entering token -> token must be preserved
        self.client.post("/settings", data={
            "starting_capital": "30000",
            "obsidian_export_present": "1",
            "v3_ibkr_query_id": "999222",
            "v3_ibkr_token": "",
        })
        with journal_app.app.app_context():
            tok, qid = journal_app._get_flex_credentials()
        self.assertEqual(tok, "secret-token-abc")
        self.assertEqual(qid, "999222")

    def test_analytics_calendar_v3_overview_handle_short_pnl_accurately(self):
        # Analytics
        resp = self.client.get("/analytics")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("496.00", html)  # 198 + 298
        self.assertIn("By Direction", html)
        self.assertIn("By Month", html)

        # Calendar (May 2026: +198 on May 3, +298 on May 5 -> +496.00 total)
        with patch("app.get_high_importance_days", return_value=[{"date": date(2026, 5, 5), "events": ["FOMC"]}]):
            resp_cal = self.client.get("/calendar?year=2026&month=5")
        self.assertEqual(resp_cal.status_code, 200)
        cal_html = resp_cal.get_data(as_text=True)
        self.assertIn("$496.00", cal_html)
        self.assertIn("$298.00", cal_html)
        self.assertIn("FOMC", cal_html)

        # v3 overview
        resp_v3 = self.client.get("/v3")
        self.assertEqual(resp_v3.status_code, 200)
        self.assertIn("$496.00", resp_v3.get_data(as_text=True))

    def test_v3_chart_view_works_without_trade_id_and_supports_embed(self):
        # Previously raised UnboundLocalError when trade_id wasn't supplied!
        resp = self.client.get("/v3/chart?symbol=NVDA&entry=2026-05-01+09:35")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("NVDA", html)
        self.assertIn("Trade Journal", html)

        resp_embed = self.client.get("/v3/chart?trade_id=1&embed=1")
        self.assertEqual(resp_embed.status_code, 200)
        self.assertNotIn('id="site-nav"', resp_embed.get_data(as_text=True))

    def test_trade_journal_r_multiple_and_obsidian_export(self):
        # Enable Obsidian export
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE settings SET value = '1' WHERE key = 'obsidian_export_enabled'")
            conn.commit()

        # NVDA trade #1: entry 100, exit 120, qty 10, comm 2 => pnl=198. Stop=95 => risk=50 => R=3.96
        resp = self.client.post("/v3/trades/1/journal", json={
            "setup": "Breakout",
            "emotion": "Calm",
            "market": "Semis",
            "stop_loss": "95",
            "take_profit": "130",
            "followed_plan": "1",
            "rating": "5",
            "tags": "A+, leader",
            "notes": "## Clean entry\nFollowed rules.",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertAlmostEqual(data["r_multiple"], 3.96, places=2)
        self.assertIsNotNone(data["obsidian_note"])

        note_file = os.path.join(self.notes_dir, data["obsidian_note"])
        self.assertTrue(os.path.exists(note_file))
        with open(note_file, encoding="utf-8") as f:
            content = f.read()
        self.assertIn("setup: \"Breakout\"", content)
        self.assertIn("r_multiple: 3.96", content)
        self.assertIn("## Clean entry", content)

        # Verify CSV export includes journal fields & computed R
        csv_resp = self.client.get("/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        csv_text = csv_resp.get_data(as_text=True)
        self.assertIn("Breakout", csv_text)
        self.assertIn("3.96", csv_text)

    def test_manual_trade_create_filter_and_delete(self):
        resp = self.client.post("/v3/trades/new", data={
            "symbol": "amd",
            "direction": "short",
            "entry_datetime": "2026-06-01T10:00",
            "entry_price": "150",
            "quantity": "10",
            "exit_datetime": "2026-06-02T15:00",
            "exit_price": "140",
            "ib_commission": "1.5",
            "setup": "Breakdown",
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("AMD", resp.get_data(as_text=True))

        # Filter by direction=short
        resp_short = self.client.get("/v3/trades?direction=short&outcome=win&sort=pnl_desc")
        self.assertEqual(resp_short.status_code, 200)
        html_short = resp_short.get_data(as_text=True)
        self.assertIn("<strong>TSLA</strong>", html_short)
        self.assertIn("<strong>AMD</strong>", html_short)
        self.assertNotIn("<strong>NVDA</strong>", html_short)

        # Delete AMD trade
        with sqlite3.connect(self.db_path) as conn:
            amd_id = conn.execute("SELECT id FROM trades WHERE symbol = 'AMD'").fetchone()[0]
        del_resp = self.client.post(f"/v3/trades/{amd_id}/delete", follow_redirects=True)
        self.assertEqual(del_resp.status_code, 200)
        with sqlite3.connect(self.db_path) as conn:
            remaining = conn.execute("SELECT COUNT(*) FROM trades WHERE symbol = 'AMD'").fetchone()[0]
        self.assertEqual(remaining, 0)

    def test_position_size_api_includes_interest_and_targets(self):
        # Capital = 25000 + 496 (trades) + 40.5 (interest) = 25536.5
        resp = self.client.get("/api/position-size?risk_pct=1&entry=100&stop=95")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertAlmostEqual(data["capital"], 25536.5, places=2)
        self.assertEqual(data["direction"], "long")
        self.assertEqual(data["targets"], {"1R": 105.0, "2R": 110.0, "3R": 115.0})
        self.assertEqual(data["shares_floor"], 51)

    def test_impact_script_works_on_v3_db(self):
        df = impact_script.load_closed_trades(self.db_path)
        self.assertEqual(len(df), 2)
        tsla = df[df["symbol"] == "TSLA"].iloc[0]
        self.assertAlmostEqual(tsla["pnl"], 298.0, places=2)
        self.assertAlmostEqual(tsla["return"], 0.10, places=4)


if __name__ == "__main__":
    unittest.main()
