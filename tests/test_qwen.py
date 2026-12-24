import unittest
from unittest.mock import patch
from src import local_qwen as qwen


class LocalQwenTest(unittest.TestCase):
    @patch.object(qwen, "MODEL", "qwen4:latest")
    @patch.object(qwen, "_post")
    def test_question(self, post):
        self.assertEqual(qwen.ask({"question": ""})[1], 400)
        self.assertEqual(qwen.ask({"question": "x", "excerpt": "x"*2401})[1], 400)
        post.assert_not_called()
        post.return_value = {"remote_host": "remote", "details": {"format": "gguf"}}
        self.assertEqual(qwen.ask({"question": "x"})[1], 503)
        self.assertEqual(post.call_count, 1)
        post.side_effect = [{"details": {"format": "gguf"}}, {"message": {"content": "Three"}}]
        payload = {"question": "How many?", "excerpt": "Three units"}
        response, status = qwen.ask(dict(payload, other="ignored", model="override"))
        self.assertEqual((status, response["answer"]), (200, "Three"))
        sent = post.call_args.args[1]
        self.assertEqual(sent["model"], "qwen4:latest")
        self.assertEqual(qwen.json.loads(sent["messages"][1]["content"]), payload)
        post.side_effect = OSError()
        self.assertEqual(qwen.ask(payload)[1], 503)
