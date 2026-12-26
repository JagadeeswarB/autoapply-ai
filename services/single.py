"""A lock that lets only one copy of a program run. The system frees it when the program ends."""
try:
    import msvcrt
except ImportError:
    msvcrt = None
    import fcntl


def take(path):
    """Return the open lock file, or None when another copy holds it."""
    file = open(path, "w")
    try:
        if msvcrt:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return None
    return file
