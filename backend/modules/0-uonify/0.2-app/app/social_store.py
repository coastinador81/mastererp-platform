"""Persistencia y proyecciones de las redes sociales (migración 157). Nada de esto lleva tokens al navegador."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .google_cloud_provider import CloudError
from .social_networks import SocialError

MAX_VIDEO = 64 * 1024 * 1024
MESSAGES = {
    'app_pending': 'Esta red todavía no tiene la app de Uonify aprobada. Te avisaremos en cuanto se pueda conectar.',
    'not_connected': 'Conecta primero esta red en Nexus.',
    'reauthorize': 'La red ha retirado el permiso. Vuelve a conectarla en Nexus.',
    'network_unavailable': 'La red no responde ahora. Vuelve a intentarlo en unos minutos.',
    'rate_limited': 'La red está limitando las publicaciones. Vuelve a intentarlo más tarde.',
    'processing_failed': 'La red no ha aceptado el vídeo. Revisa su duración y formato.',
    'processing_timeout': 'La red sigue procesando el vídeo. Revísalo en la red en unos minutos.',
    'publish_failed': 'No se ha podido publicar. No se ha enviado nada más.',
    'drive_unavailable': 'No puedo leer el vídeo en tu Drive. Comprueba que Google Drive sigue conectado.',
    'not_video': 'Solo se pueden publicar vídeos MP4.',
    'video_too_large': 'El vídeo supera 64 MB. Prueba con una versión más corta o en 720p.',
    'staging_unavailable': 'Threads necesita un enlace temporal al vídeo y aún no está configurado.',
    'not_connected_drive': 'Conecta Google Drive para publicar tus vídeos de Estudio.',
}


def row_status(network, row, app_ready):
    """Lo que ve el cliente de una red: estado, nombre de la cuenta y si publica en privado."""
    if not row:
        state = 'disconnected' if app_ready else 'app_pending'
        return {'id': network.id, 'name': network.name, 'status': state}
    return {'id': network.id, 'name': network.name, 'status': row['status'], 'account': row['account_name'],
            'privateOnly': bool(row['private_only'])}


def save_connection(connection, cipher, user_id, network, owner, granted):
    # Facebook e Instagram publican con el token de la página, que no caduca.
    access = owner.get('token') or granted['access']
    expires = (datetime.now(timezone.utc) + timedelta(seconds=granted['expiresIn'])
               if granted.get('expiresIn') and not owner.get('token') else None)
    refresh = granted.get('refresh') or (granted['access'] if network.id == 'threads' else '')
    connection.execute('''INSERT INTO social_connections(user_id,network,account_id,account_name,access_encrypted,
        refresh_encrypted,expires_at,private_only) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(user_id,network) DO UPDATE SET account_id=EXCLUDED.account_id,account_name=EXCLUDED.account_name,
        access_encrypted=EXCLUDED.access_encrypted,refresh_encrypted=EXCLUDED.refresh_encrypted,
        expires_at=EXCLUDED.expires_at,status='connected',connected_at=now()''',
        (user_id, network.id, owner['id'], owner['name'][:200], cipher.encrypt(access.encode()).decode(),
         cipher.encrypt(refresh.encode()).decode() if refresh else None, expires, network.private_until_review))


def set_publication(connection, publication_id, status, url=None, external=None, error=None):
    connection.execute('''UPDATE social_publications SET status=%s,url=COALESCE(%s,url),external_id=COALESCE(%s,external_id),
        error_code=%s,updated_at=now() WHERE id=%s''', (status, url, external, error, publication_id))


def public_publication(row):
    return {'id': str(row['id']), 'network': row['network'], 'status': row['status'], 'url': row['url'],
            **({'error': row['error_code'], 'message': MESSAGES.get(row['error_code'], MESSAGES['publish_failed'])}
               if row['error_code'] else {})}


def drive_video(connection, drive, cipher, user_id, file_id):
    """Bytes del MP4 de Estudio desde el Drive del propio cliente (su token, su archivo)."""
    row = connection.execute('SELECT refresh_encrypted FROM google_drive_connections WHERE user_id=%s', (user_id,)).fetchone()
    if not row:
        raise SocialError('not_connected_drive')
    try:
        token = drive.refresh(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
        item = drive.metadata(token, file_id)
        if item.get('mimeType') != 'video/mp4':
            raise SocialError('not_video')
        if int(item.get('size', 0)) > MAX_VIDEO:
            raise SocialError('video_too_large')
        data, _, _ = drive.content(token, file_id, max_bytes=MAX_VIDEO)
        return data
    except CloudError as error:
        raise SocialError('video_too_large' if error.code == 'file_too_large' else 'drive_unavailable') from None


def public_link(apps, video):
    """Copia temporal (1 h) para las redes que solo aceptan un enlace (Threads)."""
    bucket, region = apps.get('stagingBucket'), apps.get('stagingRegion')
    if not bucket or not region:
        raise SocialError('staging_unavailable')
    import boto3
    s3 = boto3.client('s3', region_name=region)
    key = f'publicar/{uuid4()}.mp4'
    s3.put_object(Bucket=bucket, Key=key, Body=video, ContentType='video/mp4')
    return s3.generate_presigned_url('get_object', Params={'Bucket': bucket, 'Key': key}, ExpiresIn=3600)
