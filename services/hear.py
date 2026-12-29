"""Turns one recorded answer into text, in a process of its own, so the speech model leaves the memory again afterwards.

Usage: python hear.py <folder with the packages> <model folder>
The recording comes in through standard input and is never written to the disk.
"""
import io
import json
import sys


def main():
    sys.path.insert(0, sys.argv[1])
    from faster_whisper import WhisperModel
    length = int(sys.stdin.buffer.readline())
    hint = sys.stdin.buffer.read(length).decode("utf-8")
    sound = io.BytesIO(sys.stdin.buffer.read())
    model = WhisperModel(sys.argv[2], device="cpu", compute_type="int8", local_files_only=True)
    parts, info = model.transcribe(sound, language="en", beam_size=1, vad_filter=True, initial_prompt=hint, condition_on_previous_text=False)
    text = " ".join(part.text.strip() for part in parts)
    sys.stdout.buffer.write(json.dumps({"text": text, "seconds": info.duration}).encode("utf-8"))


if __name__ == "__main__":
    main()
