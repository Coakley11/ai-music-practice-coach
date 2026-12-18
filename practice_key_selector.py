"""Render the existing owner-seeded Practice Key without an implicit first key.

The canonical restore/owner code seeds the widget before rendering. A fresh
browser must receive that value explicitly, rather than a default index 0
(Cm for minor songs) that can be echoed back as an on-change commit.
"""


def render_practice_key_selectbox(target, session, label, options, *, key, **kwargs):
    options = list(options)
    value = session.get(key)
    # This is a widget mirror only. Never infer a different owner's key here,
    # and never write a canonical key/store or invoke a user-edit callback.
    session[key] = value if value in options else None
    return target.selectbox(label, options, index=None, key=key, **kwargs)
