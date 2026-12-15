"""Send synthesized 48 kHz stereo float32 PCM to the local WebSocket relay."""

import socket


BROWSER_SAMPLE_RATE = 48_000


class BrowserAudioOutput:
    def __init__(self, port: int) -> None:
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.socket.connect(("127.0.0.1", port))
            self.socket.setblocking(False)
        except BaseException:
            self.socket.close()
            raise

    def write(self, pcm: bytes) -> None:
        # Keep each datagram below the maximum even at larger render block sizes.
        for offset in range(0, len(pcm), 8192):
            try:
                self.socket.send(pcm[offset : offset + 8192])
            except BlockingIOError:
                # A slow listener must never stall the real-time audio worker.
                return

    def close(self) -> None:
        self.socket.close()
