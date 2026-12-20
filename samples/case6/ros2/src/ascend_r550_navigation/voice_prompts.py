"""Asynchronous prerecorded Mandarin vehicle announcements."""
from collections import deque
from pathlib import Path
import shutil
import subprocess
import threading
import time


class VoicePrompts:
    def __init__(self, directory, device, log_path, enabled=True):
        self.directory = Path(directory)
        self.device = device
        self.log_path = Path(log_path)
        self.player = shutil.which('aplay')
        self.pending = deque(maxlen=4)
        self.condition = threading.Condition()
        self.closed = False
        self.enabled = enabled
        self.playing = None
        self.last = {}
        self.movement = 'stop'
        self.worker = threading.Thread(target=self.run,daemon=True)
        self.worker.start()

    def say(self, event, *, urgent=False):
        now = time.monotonic()
        with self.condition:
            cooldown = 10. if event in ('turn','forward') else 3.
            if self.closed or not self.enabled or now-self.last.get(event,-100.)<cooldown:
                return
            self.last[event] = now
            if urgent:
                self.pending.clear()
                self.pending.appendleft(event)
            elif event not in self.pending:
                self.pending.append(event)
            self.condition.notify()

    def motion(self, vx, wz):
        movement = ('reverse' if vx<-.005 else 'forward' if vx>.005 else
                    'turn' if abs(wz)>.08 else 'stop')
        if movement != self.movement:
            self.movement = movement
            if movement in ('reverse','turn','forward'):
                self.say(movement,urgent=movement=='reverse')

    def set_enabled(self, enabled):
        with self.condition:
            self.enabled = bool(enabled)
            self.pending.clear()
            self.last.clear()
            self.movement = 'stop'
            if not self.enabled and self.playing is not None and self.playing.poll() is None:
                self.playing.terminate()

    def run(self):
        with self.log_path.open('a',encoding='utf8',buffering=1) as log:
            while True:
                with self.condition:
                    self.condition.wait_for(lambda:self.closed or self.pending)
                    if self.closed and not self.pending:
                        return
                    event = self.pending.popleft()
                file = self.directory/(event+'.wav')
                if not self.player or not file.is_file():
                    print(f'{event}: audio unavailable',file=log)
                    continue
                try:
                    with self.condition:
                        if not self.enabled:
                            continue
                        process = subprocess.Popen(['nice','-n','15',self.player,'-q','-D',self.device,str(file)],
                                                   stdout=log,stderr=log)
                        self.playing = process
                    try:
                        result = process.wait(timeout=6.)
                        print(f'{event}: playback exit={result}',file=log)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                        raise
                    finally:
                        with self.condition:
                            self.playing = None
                except (OSError,subprocess.TimeoutExpired) as error:
                    print(f'{event}: {error}',file=log)

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.worker.join(timeout=8.)
