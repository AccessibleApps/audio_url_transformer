"""The bare-URL entry point used by the production wrapper keeps working."""
import os
import subprocess
import sys

from audio_url_transformer import AudioURLTransformer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_constructor_and_transform_signatures_unchanged():
    aut = AudioURLTransformer()
    assert aut.transform('https://files.example.com/a.MP3') == 'https://files.example.com/a.MP3'
    assert aut.is_audio_url('https://files.example.com/a.ogg')
    assert AudioURLTransformer(soundcloud_client_id='cid').soundcloud_api.client_id == 'cid'


def test_transform_youtube_still_returns_format_18_url(fake_ydl, load_info):
    info = load_info('youtube_vod_no_format_18')
    info['formats'].append({'format_id': '18', 'url': 'https://cdn.example.com/18.mp4',
                            'ext': 'mp4', 'acodec': 'mp4a.40.2', 'vcodec': 'avc1.42001E'})
    aut = AudioURLTransformer()
    aut.youtube_dl = fake_ydl(info)
    assert aut.transform('https://www.youtube.com/watch?v=AbCdEfGhIjK') == 'https://cdn.example.com/18.mp4'
    assert aut.youtube_dl.calls == [('https://www.youtube.com/watch?v=AbCdEfGhIjK', False, False)]


def test_transform_sndup_and_audioboom_unchanged():
    aut = AudioURLTransformer()
    assert aut.transform('http://www.sndup.net/43sc/a') == 'http://sndup.net/43sc/a'
    assert aut.transform('https://audioboom.com/boos/2502158-first') == 'https://audioboom.com/boos/2502158.mp3'


def test_package_main_prints_bare_url():
    # Runs in a child process: the in-process socket block does not apply,
    # but a direct audio URL needs no network.
    out = subprocess.check_output(
        [sys.executable, '-m', 'audio_url_transformer', 'https://files.example.com/x.mp3'],
        cwd=ROOT)
    assert out.decode().strip() == 'https://files.example.com/x.mp3'


def _youtube_with_format_18(load_info, **extra):
    info = load_info('youtube_vod_no_format_18')
    fmt = {'format_id': '18', 'url': 'https://cdn.example.com/18.mp4',
           'ext': 'mp4', 'acodec': 'mp4a.40.2', 'vcodec': 'avc1.42001E'}
    fmt.update(extra)
    info['formats'].append(fmt)
    return info


class FakeClock(object):
    def __init__(self, now):
        self.now = now
        self.slept = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def _transform_with_clock(monkeypatch, fake_ydl, info, now):
    import time
    clock = FakeClock(now)
    monkeypatch.setattr(time, 'time', clock.time)
    monkeypatch.setattr(time, 'sleep', clock.sleep)
    aut = AudioURLTransformer()
    aut.youtube_dl = fake_ydl(info)
    return aut.transform('https://www.youtube.com/watch?v=AbCdEfGhIjK'), clock


def test_transform_waits_until_format_is_available(monkeypatch, fake_ydl, load_info):
    # YouTube's googlevideo URL answers 403 until available_at (seen 2026-11-29).
    info = _youtube_with_format_18(load_info, available_at=1004)
    url, clock = _transform_with_clock(monkeypatch, fake_ydl, info, now=1000.5)
    assert url == 'https://cdn.example.com/18.mp4'
    assert clock.slept == [3.5]


def test_transform_does_not_wait_when_already_available_or_unmarked(monkeypatch, fake_ydl, load_info):
    for extra in ({'available_at': 990}, {}):
        _, clock = _transform_with_clock(monkeypatch, fake_ydl, _youtube_with_format_18(load_info, **extra), now=1000)
        assert clock.slept == [], extra


def test_transform_wait_is_capped(monkeypatch, fake_ydl, load_info):
    info = _youtube_with_format_18(load_info, available_at=5000)
    _, clock = _transform_with_clock(monkeypatch, fake_ydl, info, now=1000)
    assert clock.slept == [AudioURLTransformer.max_available_at_wait]
