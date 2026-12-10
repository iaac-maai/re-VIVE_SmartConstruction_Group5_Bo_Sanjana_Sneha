from __future__ import annotations

from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from . import pipeline

MAX_BYTES = 80 * 1024 * 1024

app = FastAPI(title="re:VIVE pipeline server", version="0.1.0")


@app.get("/api/health")
def health():
    probs = pipeline.problems()
    return {
        "ok": not probs,
        "pipeline": str(pipeline.pipeline_dir()),
        "model": str(pipeline.model_path()),
        "problems": probs,
        "tracer": pipeline.trace.TRACER,
    }


@app.post("/api/process")
async def process(
    image: Annotated[UploadFile, File()],
    width_mm: Annotated[float, Form()],
    height_mm: Annotated[float, Form()],
):
    # some browsers send HEIC or camera files without an image/* type: only refuse what is clearly not an image
    if image.content_type and image.content_type.startswith(("text/", "audio/", "video/")):
        raise HTTPException(415, "Send a photo (an image file).")
    data = await image.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The photo is larger than 80 MB.")
    if not data:
        raise HTTPException(422, "The photo is empty.")
    probs = pipeline.problems()
    if probs:
        raise HTTPException(503, "Pipeline not ready: " + "; ".join(probs))
    try:
        res = await run_in_threadpool(pipeline.process, data, width_mm, height_mm)
    except pipeline.InputError as e:
        raise HTTPException(422, str(e)) from e
    return {
        "strokes": res.strokes,
        "csv_model": res.csv_model,
        "csv_path_only": res.csv_path_only,
        "note": res.note,
        "sheet_mm": list(res.sheet_mm),
        "fit": res.fit,
        "tracer": res.tracer,
        "widths": res.widths,
        "order": res.order,
    }
