def analyze(path, mime, tick, report=lambda fraction: None):
    from .infrastructure.quality import analyze as run

    return run(path, mime, tick, report)


from .infrastructure.probe import probe as probe, sample as sample
