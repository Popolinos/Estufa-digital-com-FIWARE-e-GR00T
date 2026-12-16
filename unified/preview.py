"""Latest-only diagnostic frame; JPEG encoding runs outside the physics owner."""
import threading,time,logging
from pathlib import Path
from .scene_export import atomic
class Preview:
    def __init__(self,run_id,settings,folder='/app/results',prefix='preview'):
        self.run_id=run_id; self.settings=settings; self.path=Path(folder)/f'{prefix}_{run_id}.jpg'; self.frame=None; self.last=0; self.event=threading.Event(); self.stop=threading.Event(); self.thread=threading.Thread(target=self.loop,daemon=True); self.thread.start()
    def offer(self,image):
        now=time.monotonic()
        if now-self.last<1/self.settings['preview_capture_hz']:return False
        self.last=now; self.frame=image.copy(); self.event.set(); return True
    def loop(self):
        import cv2
        while not self.stop.is_set():
            if not self.event.wait(.2):continue
            self.event.clear(); frame=self.frame
            if frame is None:continue
            try:
                ok,buf=cv2.imencode('.jpg',cv2.cvtColor(frame,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,self.settings['preview_jpeg_quality']])
                if ok:atomic(self.path,buf.tobytes())
            except Exception:logging.exception('Preview encode failed')
    def close(self):self.stop.set(); self.event.set(); self.thread.join(timeout=2)
