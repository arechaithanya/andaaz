from .base import Transcriber

class DemoTranscriber(Transcriber):
    def transcribe(self, path, language):
        sample = "Wash half a cup of rice. Add a little ghee and cumin. Cook until the rice is soft."
        return {"text": sample, "language": "en", "segments": [], "demo": True}
