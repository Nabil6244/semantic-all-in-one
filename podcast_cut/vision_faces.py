"""macOS Vision for thumbnails: faces (box + a feature print of the face crop) and how much of the frame is text.

analyse(paths) -> {path: {"faces": [{"x","y","w","h","print":[floats]}], "text": covered fraction, "texts": [[x, y, w, h]]}}
A face also has "quality" (0-1: sharp, eyes open, facing us) when Vision can tell.
Empty dict when Vision is not available (Windows, Linux, no pyobjc-framework-Vision).
Boxes are normalised 0-1 with the origin at the bottom left, as Vision gives them.
"""
from __future__ import annotations

from typing import Dict, List, Sequence


def available() -> bool:
    try:
        import Vision  # noqa: F401
        import Quartz  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - not macOS or not installed
        return False


def _cg(path: str):
    import Quartz
    from Foundation import NSURL
    src = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
    return Quartz.CGImageSourceCreateImageAtIndex(src, 0, None) if src else None


def _print(cg) -> List[float]:
    import Vision
    import numpy as np
    req = Vision.VNGenerateImageFeaturePrintRequest.alloc().init()
    h = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, _ = h.performRequests_error_([req], None)
    res = req.results() if ok else None
    if not res:
        return []
    obs = res[0]
    raw = bytes(obs.data())
    dt = np.float32 if obs.elementType() == Vision.VNElementTypeFloat else np.float64
    return np.frombuffer(raw, dtype=dt)[: obs.elementCount()].astype(float).tolist()


def analyse(paths: Sequence) -> Dict[str, Dict]:
    if not available():
        return {}
    import Quartz
    import Vision
    out = {}
    for p in map(str, paths):
        try:
            cg = _cg(p)
            if cg is None:
                continue
            faces_r = Vision.VNDetectFaceRectanglesRequest.alloc().init()
            text_r = Vision.VNRecognizeTextRequest.alloc().init()
            text_r.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelFast)
            h = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
            h.performRequests_error_([faces_r, text_r], None)
            text, texts = 0.0, []
            for t in text_r.results() or []:
                c = t.topCandidates_(1)
                if c and len(str(c[0].string()).strip()) >= 3:
                    b = t.boundingBox()
                    text += b.size.width * b.size.height
                    texts.append([b.origin.x, b.origin.y, b.size.width, b.size.height])
            W, H = Quartz.CGImageGetWidth(cg), Quartz.CGImageGetHeight(cg)
            faces, good = [], {}
            if faces_r.results():
                q = Vision.VNDetectFaceCaptureQualityRequest.alloc().init()
                q.setInputFaceObservations_(faces_r.results())
                if h.performRequests_error_([q], None)[0]:
                    good = {str(f.uuid()): float(f.faceCaptureQuality() or 0) for f in q.results() or []}
            for f in faces_r.results() or []:
                b = f.boundingBox()
                x, y, w, hh = b.origin.x, b.origin.y, b.size.width, b.size.height
                # a little wider than the face box, so hair and jaw help tell people apart
                rx = max(0.0, (x - w * 0.15) * W)
                ry = max(0.0, (1 - y - hh - hh * 0.15) * H)
                rect = Quartz.CGRectMake(rx, ry, min(W - rx, w * 1.3 * W), min(H - ry, hh * 1.3 * H))
                crop = Quartz.CGImageCreateWithImageInRect(cg, rect)
                fp = _print(crop) if crop is not None and rect.size.width > 24 else []
                faces.append({"x": x, "y": y, "w": w, "h": hh, "print": fp, "quality": good.get(str(f.uuid()))})
            out[p] = {"faces": faces, "text": text, "texts": texts}
        except Exception:  # noqa: BLE001 - one bad frame never stops the thumbnail
            continue
    return out
