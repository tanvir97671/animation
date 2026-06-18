from __future__ import annotations

import argparse
from pathlib import Path


MARKER = "SUNNAH_VIDEO_L4_BF16_PATCH"


def patch_inference(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print(f"L4 BF16 patch already applied: {path}")
        return

    vae_before = "    vae = CausalVideoAutoencoder.from_pretrained(ckpt_path)"
    vae_after = (
        f"    # {MARKER}: avoid an FP32 VRAM peak on a 24 GB NVIDIA L4.\n"
        "    vae = CausalVideoAutoencoder.from_pretrained(ckpt_path).to(torch.bfloat16)"
    )
    t5_before = '''    text_encoder = T5EncoderModel.from_pretrained(
        text_encoder_model_name_or_path, subfolder="text_encoder"
    )'''
    t5_after = '''    text_encoder = T5EncoderModel.from_pretrained(
        text_encoder_model_name_or_path,
        subfolder="text_encoder",
        torch_dtype=torch.bfloat16,
    )'''

    if vae_before not in source or t5_before not in source:
        raise SystemExit(
            "Pinned LTX source no longer matches the expected loader. Refusing an unsafe patch."
        )
    source = source.replace(vae_before, vae_after, 1).replace(t5_before, t5_after, 1)
    path.write_text(source, encoding="utf-8", newline="\n")
    print(f"Applied L4 BF16 patch: {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inference", type=Path)
    args = parser.parse_args()
    if not args.inference.is_file():
        raise SystemExit(f"LTX inference source does not exist: {args.inference}")
    patch_inference(args.inference)


if __name__ == "__main__":
    main()
