"""Integration tests exercising the full pipeline through the real Flask
app: dataset load -> chat -> validate -> execute -> chart -> explain.

This is the automated form of the project's "final acceptance test":
load the sample dataset, ask a top-N question, confirm every stage
produced real output, then ask a causal "why" question and confirm the
system admits it cannot establish causation rather than inventing one.
"""
import unittest

import app as chatbi_app


class TestAppIntegration(unittest.TestCase):

    def setUp(self):
        self.client = chatbi_app.app.test_client()

    def test_chat_without_dataset_is_rejected_cleanly(self):
        resp = self.client.post("/api/chat", json={"question": "top products?"})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.get_json()["ok"])

    def test_full_acceptance_scenario(self):
        # 1: load the sample dataset
        resp = self.client.post("/api/dataset/sample")
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertGreater(data["row_count"], 0)
        self.assertIn("column_types", data)

        # 2: ask a normal analytical question
        resp = self.client.post("/api/chat", json={"question": "What were our top 5 products by revenue?"})
        chat = resp.get_json()
        self.assertTrue(chat["ok"], chat)
        self.assertTrue(chat["answer"])
        self.assertTrue(chat["code"])
        self.assertIsNotNone(chat["chart"])

        # 3: ask a follow-up - conversation memory should not error out
        resp = self.client.post("/api/chat", json={"question": "which one performed best?"})
        follow_up = resp.get_json()
        self.assertTrue(follow_up["ok"], follow_up)

        # 4: ask a causal question the dataset cannot actually answer
        resp = self.client.post("/api/chat", json={"question": "Why did revenue decrease in Q2?"})
        causal = resp.get_json()
        self.assertTrue(causal["ok"], causal)
        self.assertIn("cannot establish causation", causal["answer"].lower())

    def test_model_path_errors_are_plain_language(self):
        resp = self.client.post("/api/models/select", json={"path": "/nope.gguf"})
        data = resp.get_json()
        self.assertFalse(data["ok"])
        self.assertNotIn("Traceback", data["error"])

    def test_settings_round_trip(self):
        resp = self.client.post("/api/settings", json={"analysis": {"allow_charts": False}})
        self.assertTrue(resp.get_json()["ok"])
        resp = self.client.get("/api/settings")
        self.assertFalse(resp.get_json()["analysis"]["allow_charts"])
        # restore, so this test is not order-dependent on shared state
        self.client.post("/api/settings", json={"analysis": {"allow_charts": True}})


if __name__ == "__main__":
    unittest.main()
