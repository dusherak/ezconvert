"""Runs every menu action of the built app on small real files (macOS only, needs ffmpeg).

    python3 tests/convert.py ezconvert.app/Contents/MacOS/ezconvert
"""

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

APP = Path(sys.argv[1]).resolve()
# Need an AI engine, a file dialog, speech permission or a real photo.
SKIP = ("Study/", "Transcribe", "Remove BG")
SRT = "1\n00:00:00,000 --> 00:00:01,000\nHello from London\n\n2\n00:00:01,000 --> 00:00:02,000\nSee you on 12 March 2027\n"
TEXT = "Ada Lovelace met Charles Babbage in London on 5 June 1833.\nWrite to ada@example.com or see https://example.com.\n"


def run(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=300)


def must(*args):
    r = run(*args)
    if r.returncode:
        sys.exit(f"setup failed: {args}\n{r.stderr}")


def make_files(d):
    video = ["-f", "lavfi", "-i", "testsrc=size=321x241:rate=10:duration=2"]      # odd size on purpose
    sound = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
    ff = ["ffmpeg", "-loglevel", "error", "-y"]
    (d / "subs.srt").write_text(SRT)
    (d / "notes.txt").write_text(TEXT)
    (d / "table.csv").write_text('name,note\nAda,"a, b"\nZoë,"line 1\nline 2"\n', encoding="utf-8")
    must(*ff, *video, "-frames:v", "1", d / "image.png")
    must(*ff, *sound, d / "sound.wav")
    must(*ff, *video, *sound, "-i", d / "subs.srt", "-c:v", "ffv1", "-c:a", "aac", "-c:s", "srt", d / "film.mkv")
    must(*ff, *video, "-c:v", "mpeg4", d / "silent.avi")
    must("textutil", "-convert", "docx", d / "notes.txt", "-output", d / "letter.docx")
    with zipfile.ZipFile(d / "pack.zip", "w") as z:
        z.writestr("inside/notes.txt", TEXT)
    with zipfile.ZipFile(d / "book.epub", "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("OEBPS/book.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   '<dc:title>Small book</dc:title></metadata><manifest><item id="a" href="ch%201.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="a"/></spine></package>')
        z.writestr("OEBPS/ch 1.xhtml", f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body><h1>One</h1><p>{TEXT}</p></body></html>')
    with zipfile.ZipFile(d / "deck.pptx", "w") as z:
        z.writestr("ppt/slides/slide1.xml", '<?xml version="1.0"?><p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                   '<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Merger maths on 12 March 2027</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    r = run(APP, "--run", "PDF", d / "image.png")                                  # the app makes its own test PDF
    if r.returncode:
        sys.exit(f"image to PDF failed: {r.stderr}")
    Path(r.stdout.strip()).rename(d / "page.pdf")


def actions(files):
    r = run(APP, "--list", *files)
    if r.returncode:
        sys.exit(f"--list failed: {r.stderr}")
    for line in r.stdout.splitlines():
        group, arrow, children = line.partition(" ▸ ")
        yield from ([f"{group}/{c}" for c in children.split(", ")] if arrow else [line])


def problem(out):
    """Why this output is not usable, or None."""
    if not out.exists():
        return "file missing"
    if out.is_dir():
        return None if any(p.stat().st_size for p in out.rglob("*") if p.is_file()) else "empty folder"
    if not out.stat().st_size:
        return "empty file"
    if out.suffix in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".mp3", ".m4a", ".wav", ".flac", ".aiff", ".opus", ".gif", ".jpg", ".png"):
        r = run("ffmpeg", "-v", "error", "-xerror", "-i", out, "-f", "null", "-")
        return r.stderr.strip()[:300] or None if r.returncode else None
    if out.suffix == ".pdf" and not out.read_bytes().startswith(b"%PDF"):
        return "not a PDF"


def main():
    d = Path(tempfile.mkdtemp())
    make_files(d)
    singles = [[p] for p in sorted(d.iterdir())]
    pairs = [[d / "film.mkv", d / "silent.avi"], [d / "image.png", d / "page.pdf"]]
    bad = done = 0
    for files in singles + pairs:
        names = " + ".join(f.name for f in files)
        for a in actions(files):
            if a.startswith(SKIP):
                continue
            r = run(APP, "--run", a, *files)
            outs = [Path(x) for x in r.stdout.splitlines() if x]
            why = r.stderr.strip()[-300:] if r.returncode else "no output" if not outs else next(filter(None, map(problem, outs)), None)
            expected = a == "Edit/Subtitles" and files[0].name == "silent.avi" and "No subtitle track" in (why or "")
            done += 1
            if why and not expected:
                bad += 1
                print(f"FAIL {names}: {a}: {why}")
            else:
                print(f"ok   {names}: {a}")
    print(f"{done - bad} of {done} conversions work")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
