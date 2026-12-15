from __future__ import absolute_import
from logging import getLogger
logger = getLogger('audio_url_transformer')

import re
import time
from . import resolve
from . import soundcloud


class AudioURLTransformer(object):
 audio_extensions = ('.mp3', '.wav', '.ogg', '.flac', '.wma', '.m4a', '.aac', '.mp4')
 # YouTube marks some formats with available_at, a Unix time a few seconds after
 # extraction. Fetching the URL earlier gets 403, so the bare URL is held back
 # until then (as yt-dlp's own downloader does), waiting at most this many seconds.
 max_available_at_wait = 10

 def __init__(self, soundcloud_client_id=None):
  if soundcloud_client_id:
   self.soundcloud_api = soundcloud.SoundCloudAPI(soundcloud_client_id)
   logger.debug("Initialized Soundcloud support")
  self.youtube_dl = None

 def transform(self, url):
  if url.lower().endswith(self.audio_extensions):
   return url
  for (regexp, processor) in self.matches.items():
   if not regexp.search(url):
    continue
   return processor(self, url)
  raise ValueError("Unable to find a processor for url %s" % url)

 def resolve_info(self, url, capabilities=None):
  """Structured resolution; see audio_url_transformer.resolve.resolve_info.

  transform(url) is unchanged and still returns a bare URL.
  """
  ydl = None
  if resolve.needs_extractor(url, capabilities):
   self.ensure_youtube_dl()
   ydl = self.youtube_dl
  return resolve.resolve_info(url, capabilities, ydl=ydl)

 def is_audio_url(self, url):
  if url.endswith(self.audio_extensions):
   return True
  for regexp in self.matches:
   if regexp.search(url):
    return True
  return False

 def transform_soundcloud(self, url):
  return self.soundcloud_api.get_stream_url(url)

 def transform_sndup(self, url):
  return re.sub(r'(http://(?:www\.)?sndup.net/(.+)/a)', r'http://sndup.net/\2/a', url)

 def transform_twup(self, url):
  return re.sub(r'(http://(?:www\.)?twup.me/.+)', r'\1', url)

 def transform_audioboom(self, url, r):
  return r.sub(r'https://audioboom.com/boos/\1.mp3', url)

 def youtube_dl_transformer(self, url, format_ids):
  self.ensure_youtube_dl()
  info = self.youtube_dl.extract_info(url, download=False, process=False)
  for format in [i for i in info['formats'] if i['format_id'] in format_ids]:
   if format['url']:
    self.wait_until_available(format)
    return format['url']
  raise ValueError("Unable to find URL for format IDs %r" % format_ids)

 def wait_until_available(self, format):
  available_at = format.get('available_at')
  if not available_at:
   return
  wait = min(available_at - time.time(), self.max_available_at_wait)
  if wait > 0:
   logger.debug("Waiting %.1fs for format %s to become available", wait, format.get('format_id'))
   time.sleep(wait)

 def transform_youtube(self, url):
    return self.youtube_dl_transformer(url, format_ids=('18', ))

 def transform_vine(self, url):
  self.ensure_youtube_dl()
  return self.youtube_dl_transformer(url, format_ids=('h264-450', 'h264-200'))

 def transform_twitter(self, url):
  self.ensure_youtube_dl()
  info = self.youtube_dl.extract_info(url, download=False, process=False)
  return info['formats'][-1]['url']

 def transform_suno(self, url):
  import requests
  headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"}
  response = requests.get(url, headers=headers)
  response.raise_for_status()
  html = response.text
  # The audio_url is in the og:audio meta tag
  audio_match = re.search(r'<meta property="og:audio" content="([^"]+)"', html)
  if not audio_match:
   # Fallback: search for any cdn1.suno.ai mp3 URL
   audio_match = re.search(r'(https://cdn1\.suno\.ai/[a-f0-9-]+\.mp3)', html)
   if not audio_match:
    raise ValueError("Could not find audio URL in Suno page")
  return audio_match.group(1)

 def transform_peertube(self, url):
  """A PeerTube watch or embed page on any instance -> a file a player can fetch.

  Asks the instance's REST API (GET /api/v1/videos/<id>) and picks, in order:
  the audio-only file PeerTube transcodes (resolution 0, no video track), else
  the smallest web video or HLS fragmented MP4 that carries audio.  A live
  video has no files; its HLS playlist is returned.
  """
  import requests
  match = self.PEERTUBE_RE.search(url)
  api = '%s://%s/api/v1/videos/%s' % (match.group(1), match.group(2), match.group(3))
  response = requests.get(api, timeout=15)
  response.raise_for_status()
  video = response.json()
  return self.peertube_file(video)

 @staticmethod
 def peertube_file(video):
  files = list(video.get('files') or [])
  for playlist in video.get('streamingPlaylists') or []:
   files.extend(playlist.get('files') or [])
  files = [f for f in files if f.get('fileUrl') and f.get('hasAudio', True)]
  if files:
   def key(f):
    resolution = (f.get('resolution') or {}).get('id') or 0
    audio_only = resolution == 0 or f.get('hasVideo') is False
    return (not audio_only, resolution)
   return min(files, key=key)['fileUrl']
  for playlist in video.get('streamingPlaylists') or []:
   if playlist.get('playlistUrl'):
    return playlist['playlistUrl']
  raise ValueError("PeerTube video %s offers no playable file" % video.get('uuid'))

 def ensure_youtube_dl(self):
  if self.youtube_dl is None:
   import yt_dlp
   self.youtube_dl = yt_dlp.YoutubeDL(params=dict(outtmpl = u"%(title)s [%(extractor)s '%(id)s].%(ext)s", quiet=True, ))
   self.youtube_dl.add_default_info_extractors()
   logger.debug("Initialized Youtube support")

 AUDIOBOO_FM_RE = re.compile(r'https?://(?:www.)?audioboo.fm/boos/(\d+).*')
 AUDIOBOO_SHORT_RE = re.compile(r'https?://(?:www.)?boo.fm/b(\d+).*')
 AUDIOBOOM_RE = re.compile(r'https?://(?:www.)?audioboom.com/boos/(\d+).*')
 NEW_AUDIOBOOM_RE = re.compile(r'https?://(?:www.)?audioboom.com/posts/(\d+).*')
 # PeerTube runs on many hosts, so its pages are known by path: /w/<id>,
 # /videos/watch/<id> and /videos/embed/<id>, with a UUID or short UUID.
 # /w/p/<id> and /videos/watch/playlist/<id> are playlists, not videos.
 PEERTUBE_RE = re.compile(r'^(https?)://([^/?#]+)/(?:w|videos/watch|videos/embed)/(?!p/|playlist/)([0-9A-Za-z-]{8,})(?:[/?#]|$)')

 matches = {
  re.compile(r'https?://(?:www\.)?suno\.com/s/.+'): transform_suno,
  re.compile(r'(^https?://(www\.)?(m\.)?soundcloud.com/.*/.*$)'): transform_soundcloud,
  re.compile(r'(https?://(?:www\.)?sndup.net/(.+)/a)'): transform_sndup,
  re.compile(r'(https?://(?:www\.)?twup.me/.+)'): transform_twup,
  re.compile(r'(https?://(?:www\.)?(m\.)?youtube.com/watch.+)'): transform_youtube,
  re.compile(r'(https?://(?:www\.)?(m\.)?youtu.be/.+)'): transform_youtube,
  re.compile(r'https?://vine.co/.+'): transform_vine,
  re.compile(r'https?://amp.twimg.com/v/.+'): transform_twitter,
  re.compile(r'https?://twitter.com/.+/status/.+/video/.+'): transform_twitter,
  #audioboo
  AUDIOBOO_FM_RE: lambda self, url: self.transform_audioboom(url, self.AUDIOBOO_FM_RE),
  AUDIOBOO_SHORT_RE: lambda self, url: self.transform_audioboom(url, self.AUDIOBOO_SHORT_RE),
  AUDIOBOOM_RE: lambda self, url: self.transform_audioboom(url, self.AUDIOBOOM_RE),
  NEW_AUDIOBOOM_RE: lambda self, url: self.transform_audioboom(url, self.NEW_AUDIOBOOM_RE),
  PEERTUBE_RE: transform_peertube,
 }
