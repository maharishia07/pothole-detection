#!/usr/bin/env python3
"""Download dronefreak/rdd2022-rfdetr-small (Apache-2.0), export it to ONNX, shrink it to int8, smoke-test it.

Run on a laptop with internet (the weights are about 127 MB):
  pip install "rfdetr[onnxexport]" huggingface_hub onnx onnxruntime pillow numpy
  python ml/export_rfdetr.py --image some_road_photo.jpg

Output (ml/models/, not committed except the small int8 file):
  rfdetr_small_rdd2022.onnx        full-precision export (about 130 MB, do NOT commit)
  rfdetr_small_rdd2022.int8.onnx   dynamic int8 (about 35 MB, fine for git)
  rfdetr_small_rdd2022.meta.json   input/output names and shapes, class names, which class is the pothole

NOT RUN YET by the author: the rfdetr export call and class-name lookup follow the library's documented API but
have not been tried against these weights. If a step fails, the error text says which; send it back.
The model card's scores are on a mixed six-country test slice, not on Indian roads alone. Measure on Chennai photos.
Data licence: RDD2022 is CC BY-SA 4.0 (attribution in ml/LICENCES.md).
"""
import argparse, json, pathlib, sys

REPO = "dronefreak/rdd2022-rfdetr-small"
OUT = pathlib.Path(__file__).parent / "models"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="a road photo to run through the exported model as a smoke test")
    ap.add_argument("--skip-int8", action="store_true")
    ap.add_argument("--weights", help="a local RF-DETR Small checkpoint (.pth) we trained; default: download " + REPO)
    ap.add_argument("--name", default="rfdetr_small_rdd2022", help="output file name stem")
    ap.add_argument("--source", default=None, help="what to record as the model source in meta.json")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    import rfdetr

    if args.weights:
        # Our own fine-tuned checkpoint: trusted, so allow the full (pickle) load its training args need.
        model = rfdetr.RFDETRSmall(pretrain_weights=args.weights, trust_checkpoint=True)
    else:
        from huggingface_hub import hf_hub_download

        model = rfdetr.RFDETRSmall(pretrain_weights=hf_hub_download(REPO, "checkpoint_best_total.pth"))

    names = getattr(model, "class_names", None)
    print("class names reported by the model:", names)

    export_dir = OUT / "_export"
    model.export(output_dir=str(export_dir))
    produced = sorted(export_dir.glob("*.onnx"))
    if not produced:
        sys.exit("The export wrote no .onnx file into " + str(export_dir))
    full = OUT / f"{args.name}.onnx"
    produced[0].replace(full)
    print("exported:", full, round(full.stat().st_size / 1e6, 1), "MB")

    import onnxruntime as ort
    sess = ort.InferenceSession(str(full), providers=["CPUExecutionProvider"])
    meta = {
        "inputs": [(i.name, i.shape, i.type) for i in sess.get_inputs()],
        "outputs": [(o.name, o.shape, o.type) for o in sess.get_outputs()],
        "class_names": names,
        "source": args.source or (f"fine-tuned from {REPO}: {args.weights}" if args.weights else REPO),
        "licence": (
            "Apache-2.0 (base model), CC BY-SA 4.0 (RDD2022 + BharatPotHole training data)"
            if args.weights
            else "Apache-2.0 (model), CC BY-SA 4.0 (RDD2022 training data)"
        ),
    }
    # pothole is the class named 'pothole'. Index depends on the label map, so record it, never assume it.
    if isinstance(names, dict):
        meta["pothole_class_ids"] = [int(k) for k, v in names.items() if "pothole" in str(v).lower()]
    elif isinstance(names, (list, tuple)):
        meta["pothole_class_ids"] = [i for i, v in enumerate(names) if "pothole" in str(v).lower()]
    print(json.dumps(meta, indent=2, default=str))

    final = full
    if not args.skip_int8:
        from onnxruntime.quantization import QuantType, quantize_dynamic
        q = OUT / f"{args.name}.int8.onnx"
        quantize_dynamic(str(full), str(q), weight_type=QuantType.QUInt8)
        print("int8:", q, round(q.stat().st_size / 1e6, 1), "MB")
        final = q

    if args.image:
        import numpy as np
        from PIL import Image
        inp = sess.get_inputs()[0]
        h, w = int(inp.shape[2]), int(inp.shape[3])
        img = Image.open(args.image).convert("RGB").resize((w, h))
        x = (np.asarray(img, dtype=np.float32) / 255.0 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        for label, path in (("full", full), ("int8", final)):
            s = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
            outs = s.run(None, {s.get_inputs()[0].name: x})
            print(label, [(o.shape, float(o.min()), float(o.max())) for o in outs])
        print("Check that full and int8 outputs look alike; if int8 differs a lot, use the full model.")

    (OUT / f"{args.name}.meta.json").write_text(json.dumps(meta, indent=2, default=str))
    print(f"Done. Send me ml/models/{args.name}.meta.json and the int8 file (or the error above).")


if __name__ == "__main__":
    main()
