import { describe, expect, it } from 'vitest';
import { companyEmailError, isCompanyEmail } from './email';

describe('correos autorizados del Admin', () => {
  it('admite el dominio corporativo y la excepción nominativa', () => {
    expect(isCompanyEmail('persona@uonify.com')).toBe(true);
    expect(isCompanyEmail(' ETICAYSERVICIOS@GMAIL.COM ')).toBe(true);
  });

  it('no abre el acceso a otros correos externos', () => {
    expect(isCompanyEmail('otra-persona@gmail.com')).toBe(false);
    expect(isCompanyEmail('persona@uonify.com.example.test')).toBe(false);
    expect(companyEmailError('otra-persona@gmail.com')).toBe('Este correo no tiene acceso al panel.');
  });
});
