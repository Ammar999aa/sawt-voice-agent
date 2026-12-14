from types import SimpleNamespace as NS

from sawt.menu import Menu
from sawt.voice import Voice, stt_hint
from sawt.zones import Zones


class FakeAudio:
    def __init__(self):
        self.calls = []
        self.audio = NS(transcriptions=NS(create=self.transcribe), speech=NS(create=self.speech))

    def transcribe(self, **kwargs):
        self.calls.append(("stt", kwargs))
        return NS(text="  أبي كبسة  ")

    def speech(self, **kwargs):
        self.calls.append(("tts", kwargs))
        return NS(content=b"RIFF...")


def test_transcribe_asks_for_arabic_with_the_hint():
    fake = FakeAudio()
    v = Voice(fake, hint="الأحياء: العليا")
    assert v.transcribe(b"wav") == "أبي كبسة"
    _, kw = fake.calls[0]
    assert kw["language"] == "ar" and kw["prompt"] == "الأحياء: العليا"
    assert "stt" in v.timings


def test_speak_sends_spoken_numbers_not_digits():
    fake = FakeAudio()
    audio = Voice(fake).speak("المجموع 52 ريال، رقم الطلب 198328")
    _, kw = fake.calls[0]
    assert kw["input"] == "المجموع اثنين وخمسين ريال، رقم الطلب واحد تسعة ثمانية ثلاثة اثنين ثمانية"
    assert kw["response_format"] == "wav"
    assert audio == b"RIFF..."


def test_hint_lists_every_neighborhood():
    zones = Zones.load(branch_ids=Menu.load().branches)
    hint = stt_hint(zones)
    assert all(z.name_ar in hint for z in zones.zones.values())
