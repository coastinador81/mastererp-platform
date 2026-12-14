"""Publicar un vídeo de Estudio en cada red. Cada función recibe los bytes del MP4 y devuelve el id y el enlace.

Nunca se reintenta un envío: si la red no contesta, la publicación queda «fallida» y el cliente decide.
Mientras una red no apruebe la app, YouTube y TikTok publican en privado (`private=True`).
"""
from time import sleep, monotonic

import requests

from .social_networks import GRAPH, TIMEOUT, SocialError

UPLOAD_TIMEOUT = 300
WAIT_SECONDS = 15 * 60
LINKEDIN_VERSION = '202511'
TIKTOK_CHUNK = 10 * 1024 * 1024


# Códigos de la red que NO significan permiso retirado: la conexión sigue válida.
NETWORK_CODES = {
    # TikTok, app sin auditar: solo publica en cuentas privadas.
    'unaudited_client_can_only_post_to_private_accounts': 'private_account_required',
    'spam_risk_too_many_posts': 'rate_limited',
    'spam_risk_user_banned_from_posting': 'posting_blocked',
}


def _network_code(response):
    try:
        error = response.json().get('error')
    except ValueError:
        return None
    return error.get('code') if isinstance(error, dict) else None


def _check(response, code='publish_failed'):
    if response.status_code == 403:
        mapped = NETWORK_CODES.get(_network_code(response))
        if mapped:
            raise SocialError(mapped)
    if response.status_code in (401, 403):
        raise SocialError('reauthorize')
    if response.status_code == 429:
        raise SocialError('rate_limited')
    if not response.ok:
        raise SocialError(code)
    return response


def _wait(probe, done, failed, pause=5):
    """Espera a que la red procese el vídeo; `probe` devuelve su estado."""
    deadline = monotonic() + WAIT_SECONDS
    while monotonic() < deadline:
        state = probe()
        if state in done:
            return state
        if state in failed:
            raise SocialError('processing_failed')
        sleep(pause)
    raise SocialError('processing_timeout')


def youtube(http, access, account, video, post):
    status = {'privacyStatus': 'private' if post['private'] else 'public', 'selfDeclaredMadeForKids': False}
    body = {'snippet': {'title': post['title'][:100], 'description': post['caption'], 'categoryId': '22'}, 'status': status}
    start = _check(http.post('https://www.googleapis.com/upload/youtube/v3/videos',
                             params={'uploadType': 'resumable', 'part': 'snippet,status'}, json=body,
                             headers={'Authorization': 'Bearer ' + access, 'X-Upload-Content-Type': 'video/mp4',
                                      'X-Upload-Content-Length': str(len(video))}, timeout=TIMEOUT))
    item = _check(http.put(start.headers['Location'], data=video, headers={'Content-Type': 'video/mp4'},
                           timeout=UPLOAD_TIMEOUT)).json()
    return {'externalId': item['id'], 'url': 'https://www.youtube.com/watch?v=' + item['id']}


def tiktok(http, access, account, video, post):
    auth = {'Authorization': 'Bearer ' + access, 'Content-Type': 'application/json; charset=UTF-8'}
    api = 'https://open.tiktokapis.com/v2/post/publish/'
    creator = _check(http.post(api + 'creator_info/query/', headers=auth, timeout=TIMEOUT)).json().get('data', {})
    options = creator.get('privacy_level_options') or []
    privacy = 'SELF_ONLY' if post['private'] or 'PUBLIC_TO_EVERYONE' not in options else 'PUBLIC_TO_EVERYONE'
    size = len(video)
    chunk = size if size <= 64 * 1024 * 1024 else TIKTOK_CHUNK
    count = max(1, size // chunk)
    init = _check(http.post(api + 'video/init/', headers=auth, timeout=TIMEOUT, json={
        'post_info': {'title': post['caption'][:2200], 'privacy_level': privacy},
        'source_info': {'source': 'FILE_UPLOAD', 'video_size': size, 'chunk_size': chunk, 'total_chunk_count': count},
    })).json().get('data', {})
    for index in range(count):
        first = index * chunk
        last = size - 1 if index == count - 1 else first + chunk - 1
        _check(http.put(init['upload_url'], data=video[first:last + 1], timeout=UPLOAD_TIMEOUT, headers={
            'Content-Type': 'video/mp4', 'Content-Range': f'bytes {first}-{last}/{size}'}))
    publish_id = init['publish_id']

    def probe():
        data = _check(http.post(api + 'status/fetch/', headers=auth, json={'publish_id': publish_id},
                                timeout=TIMEOUT)).json().get('data', {})
        return data.get('status')
    _wait(probe, {'PUBLISH_COMPLETE', 'SEND_TO_USER_INBOX'}, {'FAILED'})
    return {'externalId': publish_id, 'url': 'https://www.tiktok.com/'}


def facebook(http, access, account, video, post):
    item = _check(http.post(f"https://graph-video.facebook.com/v24.0/{account['id']}/videos",
                            data={'description': post['caption'], 'title': post['title'], 'access_token': access},
                            files={'source': ('video.mp4', video, 'video/mp4')}, timeout=UPLOAD_TIMEOUT)).json()
    return {'externalId': item['id'], 'url': f"https://www.facebook.com/{account['id']}/videos/{item['id']}"}


def instagram(http, access, account, video, post):
    container = _check(http.post(f"{GRAPH}/{account['id']}/media", timeout=TIMEOUT, data={
        'media_type': 'REELS', 'upload_type': 'resumable', 'caption': post['caption'], 'access_token': access})).json()
    _check(http.post(container['uri'], data=video, timeout=UPLOAD_TIMEOUT, headers={
        'Authorization': 'OAuth ' + access, 'offset': '0', 'file_size': str(len(video))}))
    creation = container['id']

    def probe():
        return _check(http.get(f'{GRAPH}/{creation}', params={'fields': 'status_code', 'access_token': access},
                               timeout=TIMEOUT)).json().get('status_code')
    _wait(probe, {'FINISHED'}, {'ERROR', 'EXPIRED'})
    media = _check(http.post(f"{GRAPH}/{account['id']}/media_publish",
                             data={'creation_id': creation, 'access_token': access}, timeout=TIMEOUT)).json()
    link = _check(http.get(f"{GRAPH}/{media['id']}", params={'fields': 'permalink', 'access_token': access},
                           timeout=TIMEOUT)).json().get('permalink')
    return {'externalId': media['id'], 'url': link or 'https://www.instagram.com/'}


def threads(http, access, account, video, post, public_url=None):
    """Threads solo acepta un enlace público al vídeo: `public_url` sube una copia temporal y da su enlace."""
    if public_url is None:
        raise SocialError('staging_unavailable')
    api = 'https://graph.threads.net/v1.0'
    container = _check(http.post(f'{api}/me/threads', timeout=TIMEOUT, data={
        'media_type': 'VIDEO', 'video_url': public_url(video), 'text': post['caption'][:500],
        'access_token': access})).json()['id']

    def probe():
        return _check(http.get(f'{api}/{container}', params={'fields': 'status', 'access_token': access},
                               timeout=TIMEOUT)).json().get('status')
    _wait(probe, {'FINISHED'}, {'ERROR', 'EXPIRED'})
    item = _check(http.post(f'{api}/me/threads_publish', data={'creation_id': container, 'access_token': access},
                            timeout=TIMEOUT)).json()
    link = _check(http.get(f"{api}/{item['id']}", params={'fields': 'permalink', 'access_token': access},
                           timeout=TIMEOUT)).json().get('permalink')
    return {'externalId': item['id'], 'url': link or 'https://www.threads.net/'}


def linkedin(http, access, account, video, post):
    headers = {'Authorization': 'Bearer ' + access, 'LinkedIn-Version': LINKEDIN_VERSION,
               'X-Restli-Protocol-Version': '2.0.0', 'Content-Type': 'application/json'}
    init = _check(http.post('https://api.linkedin.com/rest/videos?action=initializeUpload', headers=headers,
                            timeout=TIMEOUT, json={'initializeUploadRequest': {
                                'owner': account['id'], 'fileSizeBytes': len(video),
                                'uploadCaptions': False, 'uploadThumbnail': False}})).json()['value']
    parts = []
    for step in init['uploadInstructions']:
        piece = video[step['firstByte']:step['lastByte'] + 1]
        answer = _check(http.put(step['uploadUrl'], data=piece, timeout=UPLOAD_TIMEOUT,
                                 headers={'Content-Type': 'application/octet-stream'}))
        parts.append(answer.headers.get('etag') or answer.headers.get('ETag'))
    _check(http.post('https://api.linkedin.com/rest/videos?action=finalizeUpload', headers=headers, timeout=TIMEOUT,
                     json={'finalizeUploadRequest': {'video': init['video'], 'uploadToken': init.get('uploadToken', ''),
                                                     'uploadedPartIds': parts}}))
    created = _check(http.post('https://api.linkedin.com/rest/posts', headers=headers, timeout=TIMEOUT, json={
        'author': account['id'], 'commentary': post['caption'][:3000], 'visibility': 'PUBLIC',
        'distribution': {'feedDistribution': 'MAIN_FEED', 'targetEntities': [], 'thirdPartyDistributionChannels': []},
        'content': {'media': {'id': init['video'], 'title': post['title'][:200]}},
        'lifecycleState': 'PUBLISHED', 'isReshareDisabledByAuthor': False}))
    urn = created.headers.get('x-restli-id') or created.headers.get('x-linkedin-id') or ''
    return {'externalId': urn, 'url': 'https://www.linkedin.com/feed/update/' + urn}


def x(http, access, account, video, post):
    auth = {'Authorization': 'Bearer ' + access}
    api = 'https://api.x.com/2/media/upload'
    media = _check(http.post(api + '/initialize', headers=auth, timeout=TIMEOUT, json={
        'media_type': 'video/mp4', 'total_bytes': len(video), 'media_category': 'tweet_video'})).json()['data']['id']
    size = 4 * 1024 * 1024
    for index, first in enumerate(range(0, len(video), size)):
        _check(http.post(f'{api}/{media}/append', headers=auth, timeout=UPLOAD_TIMEOUT,
                         data={'segment_index': str(index)},
                         files={'media': ('video.mp4', video[first:first + size], 'video/mp4')}))
    final = _check(http.post(f'{api}/{media}/finalize', headers=auth, timeout=TIMEOUT)).json().get('data', {})

    def probe():
        info = _check(http.get(api, headers=auth, params={'media_id': media, 'command': 'STATUS'},
                               timeout=TIMEOUT)).json().get('data', {})
        return (info.get('processing_info') or {'state': 'succeeded'}).get('state')
    if final.get('processing_info'):
        _wait(probe, {'succeeded'}, {'failed'})
    tweet = _check(http.post('https://api.x.com/2/tweets', headers=auth, timeout=TIMEOUT, json={
        'text': post['caption'][:280], 'media': {'media_ids': [media]}})).json()['data']
    return {'externalId': tweet['id'], 'url': f"https://x.com/i/status/{tweet['id']}"}


PUBLISHERS = {'youtube': youtube, 'tiktok': tiktok, 'facebook': facebook, 'instagram': instagram,
              'threads': threads, 'linkedin': linkedin, 'x': x}


def publish(network_id, access, account, video, post, http=None, public_url=None):
    http = http or requests.Session()
    if network_id == 'threads':
        return threads(http, access, account, video, post, public_url)
    return PUBLISHERS[network_id](http, access, account, video, post)
