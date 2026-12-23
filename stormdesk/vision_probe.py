"""Faces and text in pictures with Apple Vision (runs under a Python that has PyObjC, e.g. /opt/miniconda3).

usage: python vision_probe.py img1 img2 ...   -> one line per image: path <TAB> biggest face height (share) <TAB> faces <TAB> text area share
"""
import sys

import Quartz
import Vision
from Foundation import NSURL


def probe(path):
    url = NSURL.fileURLWithPath_(path)
    src = Quartz.CGImageSourceCreateWithURL(url, None)
    if src is None:
        return -1.0, 0, 0.0
    img = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    faces = Vision.VNDetectFaceRectanglesRequest.alloc().init()
    text = Vision.VNRecognizeTextRequest.alloc().init()
    text.setRecognitionLevel_(1)   # fast
    h = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None)
    h.performRequests_error_([faces, text], None)
    fr = faces.results() or []
    big = max((f.boundingBox().size.height for f in fr), default=0.0)
    area = sum(t.boundingBox().size.width * t.boundingBox().size.height for t in (text.results() or []))
    return big, len(fr), area




def lines(path):
    """Text lines with boxes in pixels (x0, y0, x1, y1), top-left origin."""
    url = NSURL.fileURLWithPath_(path)
    src = Quartz.CGImageSourceCreateWithURL(url, None)
    img = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    w, h = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(0)    # accurate
    Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None).performRequests_error_([req], None)
    out = []
    for r in req.results() or []:
        b = r.boundingBox()
        x0, y0 = b.origin.x * w, (1 - b.origin.y - b.size.height) * h
        out.append({"text": r.topCandidates_(1)[0].string(), "box": [round(x0), round(y0), round(x0 + b.size.width * w), round(y0 + b.size.height * h)]})
    return out


if __name__ == "__main__":
    import json as _json
    if sys.argv[1:2] == ["--lines"]:
        print(_json.dumps({p: lines(p) for p in sys.argv[2:]}))
    else:
        for p in sys.argv[1:]:
            b, n, a = probe(p)
            print(f"{p}\t{b:.3f}\t{n}\t{a:.3f}", flush=True)
