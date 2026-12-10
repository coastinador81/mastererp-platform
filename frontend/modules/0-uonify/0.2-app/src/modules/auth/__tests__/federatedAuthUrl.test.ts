import { trustedAuthUrl } from '../model/authUrl';

const origin = 'https://ai-dev.uonify.com';
const cognito = 'https://mastererp-dev-uonify-277352717693.auth.us-west-1.amazoncognito.com';

test('permite el destino exacto de autorización Google en Cognito', () => {
  expect(trustedAuthUrl(`${cognito}/oauth2/authorize?identity_provider=Google`, origin, 'google')).not.toBeNull();
  expect(trustedAuthUrl('https://accounts.google.com/o/oauth2/v2/auth', origin, 'google')).not.toBeNull();
});

test.each([
  `${cognito}/oauth2/authorize`,
  `${cognito}/oauth2/authorize?identity_provider=Other`,
  `${cognito}/logout?identity_provider=Google`,
  `${cognito}:444/oauth2/authorize?identity_provider=Google`,
  `${cognito.replace('https://', 'https://user:password@')}/oauth2/authorize?identity_provider=Google`,
  'https://other.auth.us-west-1.amazoncognito.com/oauth2/authorize?identity_provider=Google',
])('rechaza el destino no autorizado %s', url => {
  expect(trustedAuthUrl(url, origin, 'google')).toBeNull();
});
