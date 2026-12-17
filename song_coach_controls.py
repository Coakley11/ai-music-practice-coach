"""The same required segmented-control design used by the Creative tool strip."""


def selection_buttons(st, session, label, choices, *, key, default=None, **kwargs):
    choices = list(choices)
    remembered = key + "_last_choice"
    initial = default if default in choices else choices[0]
    if session.get(key) not in choices:
        session[key] = session.get(remembered) if session.get(remembered) in choices else initial
    control = getattr(st, "segmented_control", None)
    if control:
        value = control(label, choices, key=key, required=True, **kwargs)
    else:
        value = st.radio(label, choices, key=key, horizontal=True, **kwargs)
    value = value if value in choices else session[key]
    session[remembered] = value
    return value
