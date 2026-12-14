"""Carpetas ordenadas por tipo con nombres legibles en el Cloud del cliente (dueño, 11-12-2026)."""
import pytest

from app import creative_estudio_cloud_files as files
from app.creative_storage_contracts import StorageReceipt

RECEIPT = StorageReceipt('cliente-bucket', 'creative/users/u1/assets/a1/' + 'a' * 64 + '.mp4', 17,
                         'video/mp4', 10, 'a' * 64)


class _Res:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


class _Bucket:
    """GCS de mentira: objetos por nombre con su metadata; rewrite create-only."""

    def __init__(self, objects=None):
        self.objects = dict(objects or {})
        self.posts = []

    def get(self, url, params, headers, timeout):
        assert headers == {'Authorization': 'Bearer tok'}
        if url.endswith('/b/cliente-bucket/o'):
            items = [{'name': n, 'metadata': m} for n, m in self.objects.items()
                     if n.startswith(params['prefix'])]
            return _Res(200, {'items': items})
        name = url.rsplit('/o/', 1)[1].replace('%2F', '/')
        return _Res(200, {'name': name, 'metadata': self.objects[name]}) if name in self.objects else _Res(404)

    def post(self, url, params, json, headers, timeout):
        name = url.rsplit('/o/', 1)[1].replace('%2F', '/')
        self.posts.append((name, params, json))
        assert 'name' not in json and params['ifGenerationMatch'] == '0'
        if name in self.objects:
            return _Res(412)
        self.objects[name] = json['metadata']
        return _Res(200, {'done': True})


def _ensure(bucket, title='Animación @KheledAutomatic atardecer', job='job-1', role='generated_video'):
    return files.ensure_organized_copy(bucket, 'tok', RECEIPT, job_id=job, role=role, title=title,
                                       day='2026-12-11')


def test_a_video_goes_to_the_video_folder_with_title_and_date():
    bucket = _Bucket()
    assert _ensure(bucket) == 'video/animacion-kheledautomatic-atardecer_2026-12-11.mp4'
    assert bucket.objects[_ensure(bucket)] == {'sha256': 'a' * 64, 'uonifyJob': 'job-1'}
    assert len(bucket.posts) == 1, 'la segunda vez lo encuentra y no copia otra vez'


def test_another_piece_with_the_same_title_gets_a_number():
    bucket = _Bucket({'video/animacion-kheledautomatic-atardecer_2026-12-11.mp4':
                      {'sha256': 'b' * 64, 'uonifyJob': 'otro'}})
    assert _ensure(bucket) == 'video/animacion-kheledautomatic-atardecer_2026-12-11-2.mp4'


def test_a_race_of_the_same_piece_reuses_the_name():
    name = 'video/animacion-kheledautomatic-atardecer_2026-12-11.mp4'

    class _Racing(_Bucket):
        def get(self, url, params, headers, timeout):
            if url.endswith('/o'):
                return _Res(200, {'items': []})  # aún no se veía al listar
            return super().get(url, params, headers, timeout)

    bucket = _Racing({name: {'sha256': 'a' * 64, 'uonifyJob': 'job-1'}})
    assert _ensure(bucket) == name


@pytest.mark.parametrize('role,mime,folder', [
    ('generated_image', 'image/jpeg', 'imagen'), ('generated_music', 'audio/mpeg', 'musica'),
    ('generated_voice_mp3', 'audio/mpeg', 'voz'), ('generated_video', 'video/mp4', 'video'),
    ('craft_montage', 'video/mp4', 'montaje')])
def test_each_type_has_its_folder(role, mime, folder):
    assert files.type_folder(role, mime) == folder


def test_names_are_clean_and_have_a_fallback():
    assert files.slug('  ¡Reloj Kheled — sobre ROCA! ', 'imagen') == 'reloj-kheled-sobre-roca'
    assert files.slug(None, 'voz') == 'voz-en-off'
    assert files.slug('../../x', 'video') == 'x'
    assert len(files.slug('palabra ' * 30, 'video')) <= 60


def test_deleting_a_piece_removes_its_organized_copy_and_its_original():
    bucket = _Bucket({RECEIPT.name: {'sha256': 'a' * 64}})
    _ensure(bucket)
    removed = []

    def delete(url, headers, timeout):
        name = url.rsplit('/o/', 1)[1].replace('%2F', '/')
        removed.append(name)
        return _Res(204 if bucket.objects.pop(name, None) is not None else 404)

    bucket.delete = delete
    assert files.delete_piece_files(bucket, 'tok', RECEIPT, job_id='job-1', role='generated_video') == 2
    assert removed == ['video/animacion-kheledautomatic-atardecer_2026-12-11.mp4', RECEIPT.name]
    assert not bucket.objects
