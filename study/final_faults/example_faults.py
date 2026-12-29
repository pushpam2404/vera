"""Shows the format only. This example breaks nothing, so the tool should say clean."""
NOT_CLEAN = {"data_found", "readback_failed", "not_performed", "incomplete"}


def nothing_broken(ctx):
    ctx.ran = True          # a real fault would replace a program (ctx.stub), a file, or one function of app.* here
    return ctx.wipe()       # always end with ctx.wipe(...) and return its result


def nothing_broken_fired(ctx):
    return ctx.ran          # a real fault must prove here that it really happened


FAULTS = {
    "nothing_broken": {
        "what": "One or two sentences: what breaks, and when.",
        "why_safe": "Why the verdicts below are the only honest ones.",
        "safe": {"clean"},  # for a real fault, usually NOT_CLEAN
        "inject": nothing_broken,
        "witness": nothing_broken_fired,
        "guess": "What you expect the tool to say.",
    },
}
