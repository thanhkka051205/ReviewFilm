"""CPU-only acceleration for the optional OmniVoice provider. No eager torch imports."""

import os
from contextlib import contextmanager, ExitStack
from config import check_cancelled


def thread_count(requested):
    available = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    if hasattr(os, "sched_getaffinity"):
        available = min(available, len(os.sched_getaffinity(0)))
    return max(1, min(available, requested or min(6, available)))


def steps(cfg, device):
    if device != "cpu":
        return cfg.num_step
    return min(cfg.num_step, {"turbo": 6, "fast": 8, "standard": 12}[cfg.clone_preset])


def cpu_engine(torch):
    try:
        if torch.backends.mkldnn.enabled and torch.cpu._is_avx512_bf16_supported():
            return "BF16"
    except (AttributeError, RuntimeError):
        pass
    return "FP32 compact"


def convert(torch, model, engine):
    # Keep the voice codec in full precision.
    if engine == "BF16":
        for part in (model.llm, model.audio_embeddings, model.audio_heads):
            part.to(torch.bfloat16)


def pack_cfg(torch, llm, stack):
    """OmniVoice 0.2.1 pads the shorter guidance branch. Pack only the exact expected
    two-branch layout. Preserve position ids and isolate branches with a block mask."""
    layout = None
    active = None

    def before(module, args, kwargs):
        nonlocal layout, active
        active = None
        x = kwargs.get("inputs_embeds")
        mask = kwargs.get("attention_mask")
        if (
            x is None
            or mask is None
            or x.ndim != 3
            or x.shape[0] != 2
            or x.shape[1] > 768
            or mask.dtype != torch.bool
            or mask.shape != (2, 1, x.shape[1], x.shape[1])
            or kwargs.get("position_ids") is not None
            or kwargs.get("past_key_values") is not None
            or not kwargs.get("return_dict")
        ):
            return
        _, n, d = x.shape
        if layout is None or layout[0] is not mask or layout[1] != n:
            k = int(mask[1, 0, 0].sum().item())
            if k < 1 or k >= n or not bool(mask[0].all()):
                return
            expected = torch.eye(n, dtype=torch.bool)
            expected[:k, :k] = True
            if not torch.equal(mask[1, 0], expected):
                return
            block = torch.block_diag(mask[0, 0], mask[1, 0, :k, :k])[None, None]
            pos = torch.cat((torch.arange(n), torch.arange(k)))[None, :]
            layout = (mask, n, k, block, pos)
        _, _, k, block, pos = layout
        active = (n, d, k)
        kwargs.update(
            inputs_embeds=torch.cat((x[0], x[1, :k]), dim=0)[None, :, :],
            position_ids=pos,
            attention_mask=block,
            use_cache=False,
        )
        return args, kwargs

    def after(module, args, result):
        if active is None:
            return
        n, d, k = active
        flat = result[0][0]
        padded = flat.new_zeros((2, n, d))
        padded[0] = flat[:n]
        padded[1, :k] = flat[n:]
        result.last_hidden_state = padded
        return result

    stack.callback(llm.register_forward_pre_hook(before, with_kwargs=True).remove)
    stack.callback(llm.register_forward_hook(after).remove)


@contextmanager
def generation(torch, model, optimized, cancel):
    # Caller holds _MODEL_LOCK. Do not leave hooks on the shared model.
    with ExitStack() as stack:
        check_cancelled(cancel)
        if cancel is not None and hasattr(model, "register_forward_pre_hook"):

            def poll(*_):
                check_cancelled(cancel)

            stack.callback(model.register_forward_pre_hook(poll).remove)
        if (
            optimized
            and getattr(model.llm.config, "model_type", "") == "qwen3"
            and getattr(model.llm.config, "_attn_implementation", "") in {"sdpa", "eager"}
        ):
            pack_cfg(torch, model.llm, stack)
        yield
        check_cancelled(cancel)
