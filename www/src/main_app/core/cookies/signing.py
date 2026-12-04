"""Signed-cookie helpers — intentionally NOT used.

Open Question Q5 was resolved in favour of plain session-length logins stored
in the Flask signed session (see
``docs/php-to-flask-migration/14-recommendations-and-open-questions.md`` Q5
and ``15-next-plan-database-token-storage.md``).  Long-lived persistence is
the NEXT PLAN's job (database-backed tokens), not client-side encrypted
cookies — the PHP Defuse-cookie pattern carried audit findings S4/S9 and is
deliberately not ported.  This module exists only to keep the reserved tree
shape from 08-proposed-flask-architecture.md §8.1.
"""
