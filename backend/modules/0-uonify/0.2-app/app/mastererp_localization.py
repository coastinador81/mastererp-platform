"""Locale projection for an already authorized MasterERP tenant context."""
import re


def public_localization(database, context):
    if not context or 'default_locale' not in context:
        return {}
    base = context['default_locale']
    # Old customer creation ignored the locale recorded in its intake. Only the
    # untouched legacy value may use that original choice; explicit regional
    # tenant settings always win. This reads no other customer's information.
    if base == 'es':
        with database.connect() as connection:
            rows = connection.execute('''SELECT DISTINCT locale FROM admin_customer_intakes
                WHERE tenant_id=%s''', (context['tenant_id'],)).fetchall()
        choices = {row['locale'] for row in rows if isinstance(row['locale'], str)
                   and re.fullmatch(r'[a-z]{2}-[A-Z]{2}', row['locale'])}
        if len(choices) == 1:
            base = choices.pop()
    return {'localization': {'baseLocale': base, 'preferredLocale': context.get('preferred_locale')}}
