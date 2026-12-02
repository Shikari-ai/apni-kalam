"""Export Koyal Hindi 120M (NeMo, hybrid TDT/CTC) to ONNX files that sherpa-onnx reads.

Follows sherpa-onnx's own NeMo export scripts (scripts/nemo/parakeet-tdt-0.6b-v2/export_onnx.py
and scripts/nemo/fast-conformer-hybrid-transducer-ctc/export-onnx-transducer-non-streaming.py):
only the TDT transducer branch is exported, as encoder.onnx + decoder.onnx + joiner.onnx +
tokens.txt, with the metadata sherpa-onnx reads stored on the encoder.

Writes fp32 files (for the GPU) and int8 files (onnxruntime quantize_dynamic, for the CPU) into
models/koyal-hi-120m-onnx/. Needs NeMo + torch; the server never imports this file.

    C:/Users/super/koyal-try/.venv/Scripts/python.exe -X utf8 tools/export_koyal_onnx.py
    ... tools/export_koyal_onnx.py --check   # also compare ONNX encoder/joiner with PyTorch

Model: adalat-ai/koyal-hi-120m-1.0, CC-BY-4.0.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "models" / "koyal-hi-120m-onnx"
NEMO = Path(
    r"C:/Users/super/.cache/huggingface/hub/models--adalat-ai--koyal-hi-120m-1.0/snapshots/"
    r"7f2cb579598ba607b7ebb78a1b523fbcb83f4cf9/koyal-hi-120m-1.0.nemo"
)
MODEL_ID = "adalat-ai/koyal-hi-120m-1.0"


def add_meta_data(filename: Path, meta_data: dict) -> None:
    import onnx

    model = onnx.load(str(filename))
    while len(model.metadata_props):
        model.metadata_props.pop()
    for key, value in meta_data.items():
        meta = model.metadata_props.add()
        meta.key = key
        meta.value = str(value)
    onnx.save(model, str(filename))


def find_nemo() -> Path:
    if NEMO.is_file():
        return NEMO
    hub = Path.home() / ".cache" / "huggingface" / "hub" / "models--adalat-ai--koyal-hi-120m-1.0"
    hits = sorted(hub.rglob("*.nemo")) if hub.is_dir() else []
    if not hits:
        raise SystemExit(f"Koyal .nemo not found under {hub}")
    return hits[0]


def check(asr_model, out: Path) -> None:
    """Run one FLEURS clip through PyTorch and through the ONNX encoder/joiner; print the gap."""
    import numpy as np
    import onnxruntime as ort
    import soundfile as sf
    import torch

    clips = sorted(Path(r"C:/Users/super/koyal-try/pcm").glob("*.wav"))
    if not clips:
        print("check: no clip found, skipped")
        return
    audio, sr = sf.read(str(clips[0]), dtype="float32")
    assert sr == 16000
    x = torch.from_numpy(audio)[None]
    n = torch.tensor([x.shape[1]])
    with torch.no_grad():
        feats, flen = asr_model.preprocessor(input_signal=x, length=n)
        enc, elen = asr_model.encoder(audio_signal=feats, length=flen)
    for suffix in ("", ".int8"):
        sess = ort.InferenceSession(str(out / f"encoder{suffix}.onnx"), providers=["CPUExecutionProvider"])
        names = [i.name for i in sess.get_inputs()]
        o = sess.run(None, {names[0]: feats.numpy(), names[1]: flen.numpy().astype(np.int64)})
        gap = float(np.abs(o[0] - enc.numpy()).max())
        print(f"check encoder{suffix}: shape {o[0].shape} vs torch {tuple(enc.shape)}, max abs gap {gap:.2e}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    import torch
    import nemo.collections.asr as nemo_asr
    from onnxruntime.quantization import QuantType, quantize_dynamic

    t0 = time.perf_counter()
    src = find_nemo()
    print(f"restoring {src.name}", flush=True)
    asr_model = nemo_asr.models.ASRModel.restore_from(restore_path=str(src), map_location="cpu")
    asr_model.eval()

    cfg = asr_model.cfg
    pre = cfg.preprocessor
    durations = list(cfg.decoding.get("durations", []) or [])
    print(f"class {type(asr_model).__name__}  decoding {cfg.decoding.get('model_type')}  durations {durations}")
    print(f"preprocessor features {pre.features} normalize {pre.normalize} window {pre.window} "
          f"n_fft {pre.n_fft} dither {pre.dither}  subsampling {cfg.encoder.subsampling_factor}")
    # sherpa-onnx's TDT greedy search reads duration index i as "skip i frames".
    if durations and durations != list(range(len(durations))):
        raise SystemExit(f"durations {durations} are not 0..N-1; sherpa-onnx would mis-step")

    with open(out / "tokens.txt", "w", encoding="utf-8", newline="\n") as f:
        for i, s in enumerate(asr_model.joint.vocabulary):
            f.write(f"{s} {i}\n")
        f.write(f"<blk> {i + 1}\n")
    print(f"tokens.txt: {i + 2} lines")

    # Hybrid model: export the transducer (TDT) branch only, as sherpa-onnx's hybrid script does.
    asr_model.change_decoding_strategy(decoder_type="rnnt")
    asr_model.eval()
    asr_model.set_export_config({"decoder_type": "rnnt"})

    with torch.no_grad():
        asr_model.encoder.export(str(out / "encoder.onnx"))
        asr_model.decoder.export(str(out / "decoder.onnx"))
        asr_model.joint.export(str(out / "joiner.onnx"))

    normalize_type = pre.normalize
    if normalize_type == "NA":
        normalize_type = ""
    meta_data = {
        "vocab_size": asr_model.decoder.vocab_size,
        "normalize_type": normalize_type,
        "pred_rnn_layers": asr_model.decoder.pred_rnn_layers,
        "pred_hidden": asr_model.decoder.pred_hidden,
        "subsampling_factor": int(cfg.encoder.subsampling_factor),
        "model_type": "EncDecHybridRNNTCTCBPEModel",
        "version": "1",
        "model_author": "adalat-ai (NeMo)",
        # sherpa-onnx 2.0.1 decides "TDT" from the url containing "tdt"; newer builds read is_tdt.
        "url": f"https://huggingface.co/{MODEL_ID}#tdt",
        "is_tdt": 1,
        "license": "CC-BY-4.0",
        "comment": "Only the TDT transducer branch is exported",
        "feat_dim": int(pre.features),
    }
    add_meta_data(out / "encoder.onnx", meta_data)

    for m in ("encoder", "decoder", "joiner"):
        quantize_dynamic(
            model_input=str(out / f"{m}.onnx"),
            model_output=str(out / f"{m}.int8.onnx"),
            weight_type=QuantType.QUInt8 if m == "encoder" else QuantType.QInt8,
        )
    add_meta_data(out / "encoder.int8.onnx", meta_data)
    print("meta_data", meta_data)

    # Read by server/koyal_sherpa.py as provider "cuda:<this file>"; sherpa-onnx forwards the keys
    # to onnxruntime's CUDA provider. The default arena doubles on each new input length.
    # gpu_mem_limit 1.5 GiB: one decode of a 31 s answer needs 1.2 GB in all, but the pool keeps
    # memory for every length it has seen (3.9 GB over 60 clips on a 4 GB card, 2 Dec); at the cap
    # server/koyal_ear.py starts a fresh recognizer (see _rebuild_cuda).
    (out / "cuda.config").write_text("arena_extend_strategy=kSameAsRequested\ngpu_mem_limit=1610612736\n",
                                     encoding="utf-8")
    (out / "README.md").write_text(
        "# Koyal Hindi 120M, ONNX for sherpa-onnx\n\n"
        f"Exported from `{MODEL_ID}` (CC-BY-4.0, adalat-ai) by tools/export_koyal_onnx.py.\n"
        "Only the TDT transducer branch. fp32 files for CUDA, *.int8.onnx for the CPU.\n",
        encoding="utf-8",
    )
    for p in sorted(out.iterdir()):
        print(f"{p.stat().st_size / 1e6:9.1f} MB  {p.name}")
    if a.check:
        check(asr_model, out)
    print(f"done in {time.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
