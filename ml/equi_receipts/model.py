"""Load Qwen3-VL and build its inputs. Training and prediction share this file."""
import torch
from transformers import AutoProcessor, BitsAndBytesConfig, Qwen3VLForConditionalGeneration

from .contract import PROMPT
from .data import load_image

MODEL = "Qwen/Qwen3-VL-4B-Instruct"
REVISION = "ebb281ec70b05090aa6165b016eac8ec08e71b17"
END = "<|im_end|>"
NOT_QUANTIZED = ["model.visual", "lm_head"]  # matched from the start of the module name


def load_processor():
    return AutoProcessor.from_pretrained(MODEL, revision=REVISION)


def load_base():
    """4-bit language layers. The vision encoder and the output layer stay in fp16."""
    return Qwen3VLForConditionalGeneration.from_pretrained(
        MODEL,
        revision=REVISION,
        dtype=torch.float16,
        device_map={"": 0},
        attn_implementation="sdpa",
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
            llm_int8_skip_modules=NOT_QUANTIZED,
        ),
    )


def build_inputs(processor, image_path, max_image_tokens, answer=None):
    """Return (inputs, number of answer tokens). The answer, when given, ends the sequence."""
    messages = [{"role": "user", "content": [{"type": "text", "text": PROMPT}, {"type": "image"}]}]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    answer_ids = []
    if answer is not None:
        text += answer + END
        answer_ids = processor.tokenizer(answer + END, add_special_tokens=False)["input_ids"]
    inputs = processor(text=[text], images=[load_image(image_path, max_image_tokens)], return_tensors="pt")
    if answer_ids and inputs["input_ids"][0, -len(answer_ids):].tolist() != answer_ids:
        raise ValueError("the answer tokens do not line up with the end of the sequence")
    return inputs, len(answer_ids)
