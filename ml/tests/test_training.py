"""Train, resume, save and generate with a tiny random Qwen3-VL on CPU. Downloads only the tokenizer."""
import json

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("peft")

from peft import PeftModel, get_peft_model  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import Qwen3VLConfig, Qwen3VLForConditionalGeneration  # noqa: E402

import train as trainer  # noqa: E402
from equi_receipts.contract import target_text  # noqa: E402
from equi_receipts.model import END, MODEL, NOT_QUANTIZED, REVISION, build_inputs, load_processor  # noqa: E402

TARGET = {"items": [{"name": "Phở bò", "price": 65000, "quantity": 2}], "fees": {"tax": 0, "tip": 0, "service_charge": 0, "discount": 0}, "subtotal": 130000}
CONFIG = {"rank": 4, "alpha": 8, "dropout": 0.0, "max_image_tokens": 64, "epochs": 6, "learning_rate": 0.01, "accumulation": 2, "seed": 0}


@pytest.fixture(scope="module")
def processor():
    return load_processor()


@pytest.fixture
def rows(tmp_path):
    Image.effect_noise((600, 900), 80).convert("RGB").save(tmp_path / "a.jpg")
    return [{"id": str(i), "image": str(tmp_path / "a.jpg"), "target": TARGET} for i in range(3)]


def tiny_model():
    config = Qwen3VLConfig.from_pretrained(MODEL, revision=REVISION)
    text, vision = config.text_config, config.vision_config
    text.hidden_size, text.intermediate_size, text.num_hidden_layers = 64, 128, 2
    text.num_attention_heads, text.num_key_value_heads, text.head_dim = 4, 2, 16
    if getattr(text, "layer_types", None):
        text.layer_types = text.layer_types[:2]
    rope = getattr(text, "rope_parameters", None) or text.rope_scaling
    rope["mrope_section"] = [4, 2, 2]
    vision.hidden_size, vision.intermediate_size, vision.depth, vision.num_heads = 32, 64, 2, 2
    vision.out_hidden_size, vision.deepstack_visual_indexes = 64, [0]
    torch.manual_seed(0)
    return Qwen3VLForConditionalGeneration(config).float()


def test_only_language_layers_are_quantized():
    from transformers.quantizers.quantizers_utils import should_convert_module

    linear = [n for n, m in tiny_model().named_modules() if isinstance(m, torch.nn.Linear)]
    quantized = [n for n in linear if should_convert_module(n, NOT_QUANTIZED)]
    assert any("visual" in n for n in linear)
    assert quantized and all(n.startswith("model.language_model.") for n in quantized)


def test_answer_is_the_end_of_the_sequence(processor, rows):
    inputs, length = build_inputs(processor, rows[0]["image"], 64, target_text(TARGET))
    ids = inputs["input_ids"][0]
    assert processor.tokenizer.decode(ids[-length:]) == target_text(TARGET) + END
    assert processor.tokenizer.decode(ids[:-length]).endswith("<|im_start|>assistant\n")
    image_tokens = (ids == processor.tokenizer.convert_tokens_to_ids("<|image_pad|>")).sum()
    assert 32 <= image_tokens <= 72  # rounding each side to 32 pixels may pass the cap slightly


def test_incomplete_checkpoint_is_skipped(tmp_path):
    first, second = trainer.checkpoint_files(tmp_path)
    torch.save({"step": 25}, first)
    second.write_bytes(first.read_bytes()[:100])
    assert trainer.load_checkpoint(tmp_path)["step"] == 25


def test_train_resume_and_generate(processor, rows, tmp_path, monkeypatch):
    model = get_peft_model(tiny_model(), trainer.lora_config(CONFIG))
    trainable = [n for n, p in model.named_parameters() if p.requires_grad]
    assert trainable and not any("visual" in n for n in trainable)

    class Stop(Exception):
        pass

    real_save = trainer.save_checkpoint

    def save_then_stop(out, model, state, slot):
        real_save(out, model, state, slot)
        if state["step"] == 10:
            raise Stop

    monkeypatch.setattr(trainer, "save_checkpoint", save_then_stop)
    with pytest.raises(Stop):
        trainer.train(model, processor, rows, CONFIG, tmp_path, checkpoint_every=5)
    monkeypatch.setattr(trainer, "save_checkpoint", real_save)

    state = trainer.load_checkpoint(tmp_path)
    assert state["step"] == 10
    resumed = get_peft_model(tiny_model(), trainer.lora_config(CONFIG))
    trainer.set_peft_model_state_dict(resumed, state["adapter"])
    trained, loaded = trainer.get_peft_model_state_dict(model), trainer.get_peft_model_state_dict(resumed)
    assert all(torch.equal(trained[name], loaded[name]) for name in trained)
    trainer.train(resumed, processor, rows, CONFIG, tmp_path, state)
    log = [json.loads(line) for line in open(tmp_path / "log.jsonl")]
    assert [entry["step"] for entry in log] == list(range(1, 13))
    assert log[-1]["loss"] < log[0]["loss"]
    assert trainer.load_checkpoint(tmp_path) is None

    final = PeftModel.from_pretrained(tiny_model(), tmp_path / "adapter").eval()
    inputs, _ = build_inputs(processor, rows[0]["image"], 64)
    output = final.generate(**inputs, max_new_tokens=4, do_sample=False)
    assert output.shape[1] > inputs["input_ids"].shape[1]
