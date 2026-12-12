"""Unit tests for the collector function."""

import io
import json
import os
import unittest
from unittest import mock

from loader import load_handler

collector = load_handler("collector")


class CollectorTests(unittest.TestCase):
    """Tests for target parsing, metric building, and the handler."""

    def test_parse_targets(self):
        """Name=host pairs become target dictionaries."""
        targets = collector.parse_targets("fw1=10.0.0.4, fw2=10.0.0.5", 443)
        self.assertEqual(targets, [{"name": "fw1", "host": "10.0.0.4", "port": 443},
                                   {"name": "fw2", "host": "10.0.0.5", "port": 443}])

    def test_parse_targets_rejects_bad_entry(self):
        """An entry without = raises ValueError."""
        with self.assertRaises(ValueError):
            collector.parse_targets("fw1", 443)

    def test_build_metric_data(self):
        """Reachable maps to 1 and unreachable to 0, per firewall dimension."""
        data = collector.build_metric_data([{"name": "fw1", "reachable": True}, {"name": "fw2", "reachable": False}])
        self.assertEqual([d["Value"] for d in data], [1.0, 0.0])
        self.assertEqual(data[1]["Dimensions"], [{"Name": "Firewall", "Value": "fw2"}])

    @staticmethod
    def _ec2_with_enis(counts):
        """Build an EC2 mock that reports a different ENI count per instance.

        Args:
            counts: Dictionary mapping an instance ID to its ENI count. An exception value is raised instead.

        Returns:
            A mock EC2 client.
        """
        def describe(InstanceIds):
            count = counts[InstanceIds[0]]
            if isinstance(count, Exception):
                raise count
            return {"Reservations": [{"Instances": [{"NetworkInterfaces": [{}] * count}]}]}
        ec2 = mock.Mock()
        ec2.describe_instances.side_effect = describe
        return ec2

    def test_active_metric_is_one_with_data_enis_and_zero_without(self):
        """Three or more ENIs gives Fw2Active=1 and two ENIs gives Fw1Active=0."""
        ec2 = self._ec2_with_enis({"i-1": 2, "i-2": 4})
        data = collector.build_active_metric_data(ec2, "RUN123", {"fw1": "i-1", "fw2": "i-2"})
        self.assertEqual([(d["MetricName"], d["Value"]) for d in data], [("Fw1Active", 0.0), ("Fw2Active", 1.0)])

    def test_active_metric_skips_a_firewall_whose_lookup_fails(self):
        """A failed lookup leaves a gap and does not raise, so the reachability metrics still publish."""
        ec2 = self._ec2_with_enis({"i-1": RuntimeError("denied"), "i-2": 4})
        data = collector.build_active_metric_data(ec2, "RUN123", {"fw1": "i-1", "fw2": "i-2"})
        self.assertEqual([d["MetricName"] for d in data], ["Fw2Active"])

    def test_handler_publishes_active_metrics_with_reachability(self):
        """The handler sends the Active metrics in the same put_metric_data call."""
        response = {"Payload": io.BytesIO(json.dumps({"results": [{"name": "fw1", "reachable": True}]}).encode())}
        lambda_client, cloudwatch = mock.Mock(), mock.Mock()
        lambda_client.invoke.return_value = response
        clients = {"lambda": lambda_client, "cloudwatch": cloudwatch, "ec2": self._ec2_with_enis({"i-1": 4})}
        env = {"TARGETS": "fw1=10.0.0.4", "PROBE_PORT": "443", "PROBE_FUNCTION_NAME": "probe",
               "FIREWALL_INSTANCES": json.dumps({"fw1": "i-1"})}
        with mock.patch.dict(os.environ, env), mock.patch.object(
                collector.boto3, "client", side_effect=lambda name: clients[name]):
            collector.handler({}, None)
        names = [d["MetricName"] for d in cloudwatch.put_metric_data.call_args.kwargs["MetricData"]]
        self.assertEqual(names, ["ManagementReachable", "Fw1Active"])

    def _run_handler(self, probe_payload, function_error=False):
        """Run the handler with mocked AWS clients.

        Args:
            probe_payload: JSON-serializable object the fake probe returns.
            function_error: Whether the fake invoke response carries FunctionError.

        Returns:
            A tuple of (handler result, cloudwatch mock).
        """
        response = {"Payload": io.BytesIO(json.dumps(probe_payload).encode())}
        if function_error:
            response["FunctionError"] = "Unhandled"
        lambda_client, cloudwatch = mock.Mock(), mock.Mock()
        lambda_client.invoke.return_value = response
        env = {"TARGETS": "fw1=10.0.0.4", "PROBE_PORT": "443", "PROBE_FUNCTION_NAME": "probe"}
        clients = {"lambda": lambda_client, "cloudwatch": cloudwatch, "ec2": mock.Mock()}
        with mock.patch.dict(os.environ, env), mock.patch.object(
                collector.boto3, "client", side_effect=lambda name: clients[name]):
            result = collector.handler({}, None)
        return result, cloudwatch

    def test_handler_publishes_metrics(self):
        """A good probe response publishes metrics and returns a summary."""
        result, cloudwatch = self._run_handler({"results": [{"name": "fw1", "reachable": True}]})
        self.assertEqual(result, {"fw1": True})
        cloudwatch.put_metric_data.assert_called_once()

    def test_handler_raises_when_probe_fails(self):
        """A probe FunctionError raises and publishes nothing."""
        with self.assertRaises(RuntimeError):
            self._run_handler({"errorMessage": "boom"}, function_error=True)


if __name__ == "__main__":
    unittest.main()
