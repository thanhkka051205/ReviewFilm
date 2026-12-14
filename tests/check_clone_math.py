"""Optional PyTorch checks. Tiny random model, no external files."""

import threading
import unittest
import torch
from transformers import Qwen3Config, Qwen3Model
from clone_cpu import generation
from config import RenderCancelledError


class TinyModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        conf = Qwen3Config(
            num_hidden_layers=2,
            hidden_size=64,
            num_attention_heads=4,
            num_key_value_heads=2,
            head_dim=16,
            intermediate_size=128,
            vocab_size=64,
            attention_dropout=0.0,
        )
        conf._attn_implementation = "sdpa"
        self.llm = Qwen3Model(conf).eval()

    def forward(self, x, mask):
        return self.llm(inputs_embeds=x, attention_mask=mask, return_dict=True, position_ids=None)[0]


class Attention(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(31)
        self.m = TinyModel().eval()
        n, k = 27, 9
        self.x = torch.randn((2, n, 64))
        a = torch.ones((2, 1, n, n), dtype=torch.bool)
        a[1, 0] = torch.eye(n, dtype=torch.bool)
        a[1, 0, :k, :k] = True
        self.a = a
        self.k = k

    def test_valid_positions_preserved(self):
        with torch.inference_mode():
            baseline = self.m(self.x, self.a)
            seen = []

            def watch(mod, args, kw):
                seen.append(kw["inputs_embeds"].shape)

            with generation(torch, self.m, True, None):
                h = self.m.llm.register_forward_pre_hook(watch, with_kwargs=True)
                try:
                    result = self.m(self.x, self.a)
                    other = self.x.clone()
                    other[0] *= 100
                    isolated = self.m(other, self.a)
                finally:
                    h.remove()
            self.assertEqual(seen, [(1, 36, 64)] * 2)
            self.assertTrue(torch.allclose(result[0], baseline[0], atol=2e-5))
            self.assertTrue(torch.allclose(result[1, : self.k], baseline[1, : self.k], atol=2e-5))
            self.assertTrue(torch.equal(result[1, : self.k], isolated[1, : self.k]))
            self.assertFalse(self.m.llm._forward_hooks)
            self.assertFalse(self.m.llm._forward_pre_hooks)

    def test_unknown_mask_untouched(self):
        self.a[1, 0, 2, 3] = False
        with torch.inference_mode():
            expected = self.m(self.x, self.a)
            with generation(torch, self.m, True, None):
                actual = self.m(self.x, self.a)
        self.assertTrue(torch.equal(actual, expected))

    def test_interrupt_unhooks_model(self):
        stop = threading.Event()
        with self.assertRaises(RenderCancelledError), generation(torch, self.m, True, stop):
            stop.set()
            self.m(self.x, self.a)
        self.assertFalse(self.m._forward_pre_hooks)
        self.assertFalse(self.m.llm._forward_pre_hooks)
        self.assertFalse(self.m.llm._forward_hooks)
