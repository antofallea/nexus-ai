"""Single-resident-model Transformers worker. Imports are lazy for gateway-only users."""

import asyncio
import gc
import os
import re
import threading
from functools import lru_cache
from pathlib import Path

from .providers import Answer
from .schema import BackendError, Chat, Message, Route

_lock = threading.Lock()
_resident = None


def kv_bytes(config, length: int, element_size: int) -> int:
    head_dim = getattr(config, "head_dim", None) or config.hidden_size // config.num_attention_heads
    kv_heads = getattr(config, "num_key_value_heads", None) or config.num_attention_heads
    return 2 * config.num_hidden_layers * kv_heads * head_dim * length * element_size


def _load(route: Route):
    global _resident
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    directory = Path(os.environ["NEXUS_MODELS"]).resolve(strict=True)
    path = (directory / route.model).resolve(strict=True)
    if directory not in path.parents:
        raise BackendError("model path outside root")
    if _resident and _resident[0] == path:
        return _resident[1:]
    _resident = None
    gc.collect()
    device = os.getenv("NEXUS_DEVICE", "auto")
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float32
    if device == "cuda":
        torch.cuda.empty_cache()
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = (
        AutoModelForCausalLM.from_pretrained(
            path, dtype=dtype, local_files_only=True, use_safetensors=True, trust_remote_code=False
        )
        .eval()
        .to(device)
    )
    _resident = (path, tokenizer, model)
    return tokenizer, model


@lru_cache(maxsize=1)
def _decimal_tokens(tokenizer):
    vocab = tokenizer.get_vocab()
    digits = tuple(v for k, v in vocab.items() if re.fullmatch(r"[0-9]+", k))
    if not digits or tokenizer.eos_token_id is None:
        raise BackendError("integer output unavailable for this tokenizer")
    return digits, vocab.get("-")


def integer_constraint(tokenizer, start: int, cap: int):
    digits, minus = _decimal_tokens(tokenizer)
    first = [*digits, minus] if cap > 1 and minus is not None else list(digits)
    rest = [*digits, tokenizer.eos_token_id]

    def allowed(batch, sequence):
        count = len(sequence) - start
        if not count:
            return first
        if count == 1 and minus is not None and sequence[-1].item() == minus:
            return list(digits)
        return rest

    return allowed


def _run(route: Route, messages: list[Message], chat: Chat):
    import torch

    with _lock, torch.inference_mode():
        tokenizer, model = _load(route)
        ids = tokenizer.apply_chat_template(
            [m.model_dump() for m in messages],
            add_generation_prompt=True,
            tokenize=True,
            return_tensors="pt",
        ).to(model.device)
        length = ids.shape[1] + chat.max_tokens
        if length > min(
            route.window, getattr(model.config, "max_position_embeddings", route.window)
        ):
            raise BackendError("local context overflow")
        if model.device.type == "cuda":
            free, _ = torch.cuda.mem_get_info()
            if kv_bytes(model.config, length, model.dtype.itemsize) > free * 0.8:
                raise BackendError("insufficient KV headroom")
        params = {"do_sample": bool(chat.temperature)}
        if chat.nexus.output_format == "integer_grammar":
            params["prefix_allowed_tokens_fn"] = integer_constraint(
                tokenizer, ids.shape[1], chat.max_tokens
            )
        if chat.temperature:
            params["temperature"] = chat.temperature
        output = model.generate(
            input_ids=ids,
            attention_mask=torch.ones_like(ids),
            use_cache=True,
            max_new_tokens=chat.max_tokens,
            pad_token_id=tokenizer.eos_token_id,
            **params,
        )
        new = output[0, ids.shape[1] :]
        text = tokenizer.decode(new, skip_special_tokens=True)
        if chat.nexus.output_format == "integer_grammar" and not re.fullmatch(r"-?[0-9]+", text):
            raise BackendError("integer constraint failed")
        return Answer(
            text,
            ids.shape[1],
            len(new),
            "length"
            if len(new) == chat.max_tokens and new[-1].item() != tokenizer.eos_token_id
            else "stop",
        )


async def generate(route: Route, messages: list[Message], chat: Chat):
    try:
        return await asyncio.to_thread(_run, route, messages, chat)
    except Exception as e:
        raise BackendError("local inference failed") from e
