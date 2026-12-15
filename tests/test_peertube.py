"""PeerTube pages on any instance resolve through the instance's REST API.

The fixture is video.blender.org's real answer for GET /api/v1/videos/o3XdtSYTnv2LYxRsf8Mndz
(PeerTube 8.3.1, fetched 2026-12-14), trimmed to the fields the handler reads.
"""
import copy
import json
import os

import pytest

from audio_url_transformer import AudioURLTransformer

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures', 'peertube_video.json')
AUDIO_ONLY = 'https://video.blender.org/object-storage/web_videos/1effe9c9-882d-4eec-8469-f3445d319cd2-0.mp4'
WEB_480 = 'https://video.blender.org/object-storage/web_videos/709aa7d2-5d70-42a2-a963-8c87b543a6db-480.mp4'


@pytest.fixture
def video():
    with open(FIXTURE) as f:
        return json.load(f)


class FakeResponse(object):
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return copy.deepcopy(self.body)


@pytest.fixture
def api(monkeypatch, video):
    import requests
    calls = []

    def get(url, timeout=None):
        calls.append(url)
        return FakeResponse(video)

    monkeypatch.setattr(requests, 'get', get)
    return calls


@pytest.mark.parametrize('page, api_url', [
    ('https://video.blender.org/w/o3XdtSYTnv2LYxRsf8Mndz',
     'https://video.blender.org/api/v1/videos/o3XdtSYTnv2LYxRsf8Mndz'),
    ('https://video.blender.org/videos/watch/b29290cc-dc51-4a12-bcb2-2aa5fece7605?start=1m',
     'https://video.blender.org/api/v1/videos/b29290cc-dc51-4a12-bcb2-2aa5fece7605'),
    ('http://tube.example.org:8080/videos/embed/o3XdtSYTnv2LYxRsf8Mndz',
     'http://tube.example.org:8080/api/v1/videos/o3XdtSYTnv2LYxRsf8Mndz'),
])
def test_page_resolves_to_audio_only_file(api, page, api_url):
    assert AudioURLTransformer().transform(page) == AUDIO_ONLY
    assert api == [api_url]


def test_playlist_pages_are_not_videos():
    aut = AudioURLTransformer()
    for page in ('https://video.blender.org/w/p/io5BFhWVysXyiU5Gi2VMkK',
                 'https://zensky-pj.com/videos/watch/playlist/8cc09078-2de6-4607-913e-499883c2c4c5'):
        assert not aut.is_audio_url(page)


def test_without_audio_only_the_smallest_file_with_audio(video):
    video['files'] = [f for f in video['files'] if f['resolution']['id'] != 0]
    assert AudioURLTransformer.peertube_file(video) == WEB_480


def test_hls_only_video_uses_its_smallest_fragmented_mp4(video):
    video['files'] = []
    assert AudioURLTransformer.peertube_file(video).endswith('-480-fragmented.mp4')


def test_live_video_gets_its_hls_playlist(video):
    video['files'] = []
    video['streamingPlaylists'][0]['files'] = []
    assert AudioURLTransformer.peertube_file(video).endswith('-master.m3u8')


def test_no_files_raises(video):
    video['files'] = []
    video['streamingPlaylists'] = []
    with pytest.raises(ValueError):
        AudioURLTransformer.peertube_file(video)
