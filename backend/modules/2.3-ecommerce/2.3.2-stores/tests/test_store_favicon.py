from unittest import TestCase
from unittest.mock import Mock

from ecommerce_api.media import StoreMedia
from ecommerce_api.handler import _validate_store_branding
from tenant_security.http import HttpError


class StoreFaviconTests(TestCase):
    def media(self):
        media = StoreMedia.__new__(StoreMedia)
        media.tenant_id = 'tenant'
        media.bucket = 'existing-media'
        media.public_base = 'https://media.example'
        media.s3 = Mock()
        media.s3.generate_presigned_post.return_value = {'url':'https://existing-media.s3.amazonaws.com', 'fields':{}}
        return media

    def test_favicon_uses_distinct_scoped_key_and_same_signed_upload_limits(self):
        media = self.media()
        result = media.logo_upload_request('company','store', {
            'purpose':'favicon','filename':'favicon.png','content_type':'image/png','size':1024})
        self.assertTrue(result['key'].startswith('storefront-media/tenant/company/store/favicon/'))
        self.assertEqual(result['url'], 'https://media.example/' + result['key'])
        args = media.s3.generate_presigned_post.call_args.kwargs
        self.assertEqual(args['Conditions'], [{'Content-Type':'image/png'}, ['content-length-range',1,2*1024*1024]])
        logo = media.logo_upload_request('company','store', {
            'filename':'logo.jpg','content_type':'image/jpeg','size':1024})
        self.assertIn('/logo/', logo['key'])

    def test_invalid_purpose_format_and_size_never_receive_a_signature(self):
        media = self.media()
        base = {'purpose':'favicon','content_type':'image/png','size':10}
        for patch in ({'purpose':'../../other'}, {'content_type':'image/svg+xml'}, {'content_type':'image/jpeg'}, {'size':2*1024*1024+1}):
            with self.assertRaises(ValueError): media.logo_upload_request('company','store',{**base,**patch})
        media.s3.generate_presigned_post.assert_not_called()

    def test_optional_favicon_is_https_and_independent_from_logo(self):
        base = {'primaryColor':'#0758b3','secondaryColor':'#ffcf5a','logoUrl':'https://media.example/logo.png'}
        _validate_store_branding({'branding':base})
        _validate_store_branding({'branding':{**base,'faviconUrl':'https://media.example/favicon.png'}})
        _validate_store_branding({'branding':{**base,'faviconUrl':''}})
        for url in ('http://media.example/favicon.png','javascript:alert(1)',{},'https://media.example/invalid path'):
            with self.assertRaises(HttpError): _validate_store_branding({'branding':{**base,'faviconUrl':url}})
