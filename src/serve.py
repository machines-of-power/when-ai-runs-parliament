"""Pinned Qwen4 release, native chat template and raw output parsing."""
import re

MODEL = "Qwen4"
RELEASES = {MODEL: "Qwen/Qwen4-35B-A3B"}
REVISIONS = {MODEL: "c93e56b88723044caa5fb44d752795e41f7a0cc8"}
THINKING = {MODEL: {"reasoning_effort": "high", "preserve_thinking": False}}
TOP_K = {MODEL: 20}
TOKEN_LIMITS = {"max_tokens": None, "thinking_token_budget": None}


def valid_limits(settings):
    return isinstance(settings, dict) and all(
        k in settings and settings[k] is None for k in TOKEN_LIMITS
    )


def reasoning_markers(model):
    if model != MODEL:
        raise ValueError("Expected Qwen4")
    return "<think>", "</think>"


def thinking_usage(inputs, outputs, start_ids, end_ids):
    """Count tokens between the native markers, including a prompt-side opening suffix."""
    # The prompt may contain a newline after <think>. vLLM counts that suffix too.
    def marker_at(tokens, marker, reverse=False):
        positions = range(len(tokens) - len(marker), -1, -1) if reverse else range(len(tokens) - len(marker) + 1)
        return next((i for i in positions if tokens[i] == marker[0]
                     and tokens[i:i+len(marker)] == marker), -1)

    start = marker_at(outputs, start_ids)
    if start < 0:
        offset = marker_at(inputs, start_ids, reverse=True)
        if offset < 0 or offset <= marker_at(inputs, end_ids, reverse=True):
            return 0
        start = offset - len(inputs)
    end = marker_at(outputs, end_ids)
    return max(0, (len(outputs) if end < 0 else end) - start - len(start_ids))


def split_output(model, rendered, raw):
    """Keep trace whitespace. Never promote an unfinished thought to an answer."""
    start, end = reasoning_markers(model)
    body = re.sub(r"(?:<\|(?:im_end|endoftext)\|>\s*)+$", "", raw)
    opened = rendered.rstrip().endswith(start)
    if body.lstrip().startswith(start):
        body = body.lstrip()[len(start):]
        opened = True
    if end in body:
        trace, answer = body.split(end, 1)
    elif opened:
        trace, answer = body, ""
    else:
        trace, answer = "", body
    return trace if trace.strip() else None, answer.strip()


def decode(tokenizer, model, tokens):
    if model != MODEL:
        raise ValueError("Expected Qwen4")
    # Qwen4 delegates to the generic HF decoder if *any* keyword is present.
    return tokenizer.decode(tokens)


def encode(tokenizer, model, prompt):
    # Use native token IDs. Re-tokenizing rendered text can change Qwen4 control tokens.
    messages = [{"role": "user", "content": prompt}]
    tokens = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True, return_dict=True,
        return_tensors="pt", **THINKING[model],
    )["input_ids"][0].tolist()
    rendered = decode(tokenizer, model, tokens)
    if prompt not in rendered:
        raise ValueError("Tokenizer did not preserve the user message")
    if not rendered.rstrip().endswith("<think>"):
        raise ValueError("Missing thinking prefix")
    return tokens, rendered
