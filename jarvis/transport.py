"""Shared HTTP framing check for streaming provider responses."""
from http.client import IncompleteRead


def read_chunk(response, size):
    # HTTPResponse.read1() can return EOF with bytes still due under Content-Length.
    # Chunked responses have length=None and are framed by http.client itself.
    chunk = response.read1(size)
    if not chunk and getattr(response, 'length', None):
        raise IncompleteRead(b'')
    return chunk
