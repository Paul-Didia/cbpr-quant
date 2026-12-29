import pathlib
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))

from analysis_queue_worker import AnalysisQueueWorker, TERMINAL_AVAILABLE_AT
from twelve_data_budget import TwelveDataDeferredError


class AnalysisFailureTests(unittest.TestCase):
    def assert_only_queue_updated(self, error, attempts, expected_prefix, terminal):
        worker = AnalysisQueueWorker.__new__(AnalysisQueueWorker)
        worker.max_attempts = 4
        worker._request = Mock()
        job = {"asset_id": "test-asset", "timeframe": "4h", "model_version": "cbpr", "attempts": attempts}

        worker._fail_job(job, error)

        worker._request.assert_called_once()
        route = worker._request.call_args
        self.assertEqual(route.args, ("PATCH", "/rest/v1/analysis_queue_iOS"))
        self.assertEqual(route.kwargs["params"]["asset_id"], "eq.test-asset")
        body = route.kwargs["body"]
        self.assertEqual(body["status"], "failed")
        self.assertTrue(body["last_error"].startswith(expected_prefix))
        self.assertEqual(body["available_at"] == TERMINAL_AVAILABLE_AT, terminal)
        return body

    def test_generic_http_404_does_not_disable_catalogue_asset(self):
        self.assert_only_queue_updated(RuntimeError("HTTP 404: upstream request failed"), 1, "[permanent]", True)

    def test_unknown_symbol_does_not_disable_catalogue_asset(self):
        self.assert_only_queue_updated(RuntimeError("invalid symbol"), 1, "[permanent]", True)

    def test_transient_error_keeps_retry(self):
        self.assert_only_queue_updated(RuntimeError("temporary error"), 1, "[retryable]", False)

    def test_retry_limit_does_not_disable_catalogue_asset(self):
        self.assert_only_queue_updated(RuntimeError("temporary error"), 4, "[attempts_exhausted]", True)

    def test_provider_budget_deferral_does_not_consume_attempt(self):
        body = self.assert_only_queue_updated(TwelveDataDeferredError("budget deferred"), 2, "[budget_deferred]", False)
        self.assertEqual(body["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
