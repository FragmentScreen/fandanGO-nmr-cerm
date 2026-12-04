import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, mock_open, patch


module_path = Path(__file__).resolve().parents[1] / "nmrcerm/actions/send_metadata.py"
spec = importlib.util.spec_from_file_location("send_metadata_under_test", module_path)
metadata = importlib.util.module_from_spec(spec)
sqlite_db = types.ModuleType("nmrcerm.db.sqlite_db")
sqlite_db.get_project_value = MagicMock()
with patch.dict(sys.modules, {"nmrcerm.db.sqlite_db": sqlite_db}):
    spec.loader.exec_module(metadata)


class FakeField:
    def __init__(self, record_id, field_type, data, description):
        self.id = f"{field_type}-{data.get('name', data.get('id', data.get('expno')))}"
        self.field_type = field_type
        self.data = data
        self.description = description


class SendMetadataTests(unittest.TestCase):
    def upload(self, samples, push_field=None):
        visit = MagicMock()
        visit.create_bucket.return_value.id = "bucket"
        if push_field is not None:
            visit.push_safe_cli.side_effect = push_field
        client = MagicMock()
        client.new_data_manager.return_value = visit
        record = MagicMock()
        record.id = "record"

        with patch.object(metadata, "get_project_value", side_effect=["123", "metadata.json"]), \
                patch.object(metadata, "AriaClient", return_value=client), \
                patch.object(metadata, "Record", return_value=record), \
                patch.object(metadata, "Field", FakeField), \
                patch.object(metadata.time, "sleep"), \
                patch("builtins.open", mock_open(read_data=json.dumps(samples))):
            result = metadata.send_metadata("project")
        return result, visit

    def test_tracks_all_levels_and_isolates_each_upload(self):
        samples = [{
            "name": "sample",
            "experimentDTO": [{
                "id": "dataset",
                "experimentList": [{"expno": 1}, {"expno": 2}],
            }],
        }]

        for _ in range(2):
            (success, info), visit = self.upload(samples)
            self.assertTrue(success)
            self.assertEqual(info["records_created"], 1)
            self.assertEqual(info["fields_created"], 4)
            self.assertEqual(
                [field["description"] for field in info["fields_detail"]],
                ["Sample data for sample", "sample_Dataset_dataset",
                 "Experiment 1 data", "Experiment 2 data"],
            )
            self.assertEqual(info["failed_operations"], [])
            self.assertEqual(visit.push_safe_cli.call_count, 5)

    def test_records_failures_at_each_level_and_continues(self):
        samples = [
            {"name": "bad sample"},
            {"name": "good sample", "experimentDTO": [
                {"id": "bad dataset"},
                {"id": "good dataset", "experimentList": [
                    {"expno": 1}, {"expno": 2},
                ]},
            ]},
            {"name": "later sample"},
        ]

        def push(item):
            if isinstance(item, FakeField) and (
                item.data.get("name") == "bad sample"
                or item.data.get("id") == "bad dataset"
                or item.data.get("expno") == 1
            ):
                raise RuntimeError("push failed")

        (success, info), visit = self.upload(samples, push)
        self.assertTrue(success)
        self.assertEqual(info["fields_created"], 4)
        self.assertEqual(
            [field["description"] for field in info["fields_detail"]],
            ["Sample data for good sample", "good sample_Dataset_good dataset",
             "Experiment 2 data", "Sample data for later sample"],
        )
        self.assertEqual(info["failed_operations"], [
            "Sample bad sample: push failed",
            "Dataset bad dataset: push failed",
            "Experiment 1 in dataset good dataset: push failed",
        ])
        self.assertEqual(visit.push_safe_cli.call_count, 8)


if __name__ == "__main__":
    unittest.main()
