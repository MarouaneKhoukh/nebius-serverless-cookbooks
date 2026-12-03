import hashlib
import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, PngImagePlugin

import worker


class Missing(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class MemoryStore:
    exceptions = SimpleNamespace(ClientError=Missing)

    def __init__(self, data=None, metadata=None):
        self.data = data
        self.metadata = metadata or {}

    def get_object(self, **kwargs):
        if self.data is None:
            raise Missing()
        return {"Body": io.BytesIO(self.data), "Metadata": self.metadata}


class TestGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.template = json.loads((root / "workflow-api.json").read_text())
        cls.cases = json.loads((root / "prompts.json").read_text())
        cls.graphs = worker.make_graphs(cls.template, cls.cases)

    def test_api_graph_matches_saved_graph_wiring(self):
        expected = {"5": [], "6": [("20", 1)], "7": [("20", 1)],
                    "8": [("13", 0), ("20", 2)], "13": [("20", 0), ("6", 0), ("7", 0), ("14", 0), ("22", 0), ("5", 0)],
                    "14": [], "20": [], "22": [("20", 0)], "27": [("8", 0)]}
        actual = {k: [tuple(v) for v in node["inputs"].values() if isinstance(v, list)] for k, node in self.template.items()}
        self.assertEqual(actual, expected)
        self.assertEqual(self.template["22"]["inputs"]["steps"], 1)
        self.assertEqual(self.template["14"]["inputs"]["sampler_name"], "euler_ancestral")
        self.assertEqual(self.template["20"]["inputs"]["ckpt_name"], "SDXL-TURBO/" + worker.MODEL_FILE)

    def test_each_graph_uses_its_own_seed_and_prompt(self):
        self.assertEqual(list(self.graphs), ["canal", "greenhouse", "rooftop"])
        for case in self.cases:
            graph = self.graphs[case["id"]]
            self.assertEqual(graph["13"]["inputs"]["noise_seed"], case["seed"])
            self.assertEqual(graph["6"]["inputs"]["text"], case["prompt"])
            self.assertEqual(graph["27"]["inputs"]["filename_prefix"], case["id"])
        self.assertEqual(self.template["27"]["inputs"]["filename_prefix"], "ComfyUI")

    def test_rejects_conflicting_or_unsafe_prompt_ids(self):
        for cases in [[], [self.cases[0], self.cases[0]], [dict(self.cases[0], id="../outside")]]:
            with self.assertRaises(ValueError):
                worker.make_graphs(self.template, cases)

    def test_reuse_requires_correct_image_graph_and_checksum(self):
        graph = self.graphs["canal"]
        meta = PngImagePlugin.PngInfo()
        meta.add_text("prompt", json.dumps(graph))
        stream = io.BytesIO()
        Image.new("RGB", (512, 512), "blue").save(stream, format="PNG", pnginfo=meta)
        data = stream.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        store = MemoryStore(data, {"graph": worker.fingerprint(graph), "sha256": digest})
        self.assertIsNone(worker.saved_result(MemoryStore(), "bucket", "key", graph))
        self.assertEqual(worker.saved_result(store, "bucket", "key", graph), digest)
        with self.assertRaisesRegex(ValueError, "Different graph"):
            worker.saved_result(store, "bucket", "key", self.graphs["rooftop"])
        store.metadata["sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "checksum"):
            worker.saved_result(store, "bucket", "key", graph)
        with self.assertRaisesRegex(ValueError, "different ComfyUI"):
            worker.inspect_png(data, self.graphs["greenhouse"])
