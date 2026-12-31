"""Check native thinking markers and chat template boundaries offline."""
import unittest
from types import SimpleNamespace

from src.serve import (
    RELEASES,
    REVISIONS,
    THINKING,
    TOP_K,
    encode,
    reasoning_markers,
    split_output,
    thinking_usage,
)


class ServingTests(unittest.TestCase):
    def test_only_the_scheduled_release_is_supported(self):
        self.assertEqual(RELEASES, {"Qwen4": "Qwen/Qwen4-35B-A3B"})
        self.assertEqual(REVISIONS, {"Qwen4": "c93e56b88723044caa5fb44d752795e41f7a0cc8"})
        self.assertEqual(THINKING, {"Qwen4": {"reasoning_effort": "high", "preserve_thinking": False}})
        self.assertEqual(TOP_K, {"Qwen4": 20})
        with self.assertRaises(ValueError):
            split_output("other", "", "yes")

    def test_thinking_prefix_and_control_markers(self):
        for prefix, opener in [("assistant\n<think>\n", ""), ("", "<think>")]:
            with self.subTest(prefix=prefix):
                self.assertEqual(split_output("Qwen4", prefix, opener + "\ntext\n</think> yes<|im_end|>"),
                                 ("\ntext\n", "yes"))
                self.assertEqual(split_output("Qwen4", prefix, opener + "</think>no<|endoftext|>"), (None, "no"))
                self.assertEqual(split_output("Qwen4", prefix, opener + "uncertain"), ("uncertain", ""))

    def test_token_count_includes_prompt_side_prefix(self):
        self.assertEqual(reasoning_markers("Qwen4"), ("<think>", "</think>"))
        self.assertEqual(thinking_usage([8,1,2,9], [4,5,6,7], [1,2], [6,7]), 3)
        self.assertEqual(thinking_usage([8], [1,2,4,5,6,7,8], [1,2], [6,7]), 2)
        self.assertEqual(thinking_usage([8], [5], [1], [6]), 0)
        self.assertEqual(thinking_usage([1], [6,5], [1], [6]), 0)
        self.assertEqual(thinking_usage([1], [5]*1200, [1], [6]), 1200)

    def test_native_template_and_returned_tokens(self):
        class Tokenizer:
            @staticmethod
            def apply_chat_template(messages, **kwargs):
                self.assertEqual(len(messages), 1)
                self.assertEqual(messages[0]["role"], "user")
                self.assertTrue(kwargs["tokenize"])
                self.assertFalse(kwargs["preserve_thinking"])
                self.assertEqual(kwargs["reasoning_effort"], "high")
                return {"input_ids": [SimpleNamespace(tolist=lambda: [1, 2, 3])]}

            @staticmethod
            def decode(ids):
                return "Please read the instructions.<think>" if ids == [1, 2, 3] else "text</think>Yes<|im_end|>"

        self.assertEqual(encode(Tokenizer(), "Qwen4", "Please read the instructions."),
                         ([1, 2, 3], "Please read the instructions.<think>"))
        with self.assertRaises(ValueError):
            encode(Tokenizer(), "Qwen4", "different")
