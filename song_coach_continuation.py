"""Recover a stored original without rewriting any previously generated event."""
from dataclasses import replace

def original_passage(music, length):
    end=music.start+int(length)-1
    if end>=music.end:
        return music
    phrases=tuple(p for p in music.phrases if p.end<=end)
    if not phrases or phrases[-1].end!=end:
        raise ValueError("Generate a new exercise to use one continuation challenge. Your previous music and source idea remain saved.")
    return replace(music,end=end,phrases=phrases)
