/**
 * Acceso del equipo: solo correos del dominio de la empresa (servidor de correo propio
 * de Uonify), un código enviado al correo y la verificación en dos pasos.
 */
export const COMPANY_DOMAIN = 'uonify.com';
export const EXTERNAL_ADMIN_EMAILS = new Set(['eticayservicios@gmail.com']);

/** Minúsculas y sin espacios alrededor. */
export function normalizeEmail(value: string): string {
  return value.trim().toLowerCase();
}

const LOCAL_PART = /^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$/;

/**
 * Correo autorizado: dominio corporativo exacto o una excepción nominativa aprobada.
 * Nunca se permite un proveedor completo, como gmail.com.
 */
export function isCompanyEmail(value: string): boolean {
  const email = normalizeEmail(value);
  const at = email.lastIndexOf('@');
  if (at <= 0 || email.indexOf('@') !== at) return false;
  const local = email.slice(0, at);
  const domain = email.slice(at + 1);
  const valid = LOCAL_PART.test(local) && !local.includes('..');
  return valid && (domain === COMPANY_DOMAIN || EXTERNAL_ADMIN_EMAILS.has(email));
}

/** Error que se enseña bajo el campo, o null si el correo sirve. */
export function companyEmailError(value: string): string | null {
  const email = normalizeEmail(value);
  if (!email) return 'Escribe tu correo de empresa.';
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return 'Escribe un correo válido.';
  if (!isCompanyEmail(email)) return 'Este correo no tiene acceso al panel.';
  return null;
}

/** Código de 6 cifras (correo y aplicación de autenticación); admite espacios al pegar. */
export function cleanCode(value: string): string {
  return value.replace(/\s+/g, '');
}

export function isSixDigitCode(value: string): boolean {
  return /^\d{6}$/.test(cleanCode(value));
}

/** Código de recuperación: 8 caracteres en dos grupos («K7QD-M2XP»). */
export function normalizeRecoveryCode(value: string): string {
  const compact = value.replace(/[\s-]+/g, '').toUpperCase();
  return compact.length === 8 ? `${compact.slice(0, 4)}-${compact.slice(4)}` : compact;
}

export function isRecoveryCode(value: string): boolean {
  return /^[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(normalizeRecoveryCode(value));
}

/** «laura@uonify.com» → «l••••@uonify.com». */
export function maskEmail(value: string): string {
  const email = normalizeEmail(value);
  const at = email.indexOf('@');
  if (at <= 0) return email;
  return `${email[0]}${'•'.repeat(Math.max(3, Math.min(6, at - 1)))}${email.slice(at)}`;
}
